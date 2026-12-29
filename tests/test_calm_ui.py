import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PIL import Image
from PyQt5.QtCore import QSettings
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication

from bandwagon.app import Analyzer
from bandwagon.models import Lane
from bandwagon.export_dialog import DEFAULT_OPTIONS, render_export
from bandwagon.theme import LANE_PALETTE


class CalmUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        settings_path = str(Path(self.temp.name) / 'layout.ini')
        self.enterContext(patch('bandwagon.app.QSettings',
                                side_effect=lambda *args: QSettings(settings_path, QSettings.IniFormat)))
        self.win = Analyzer()
        self.source = Image.new('RGB', (160, 120), (138, 150, 160))
        self.win._orig = self.source.copy()
        self.win._after_load('focus.png')
        self.win.lanes = [Lane(0, 10, 60), Lane(1, 90, 140)]
        self.win.gel.set_lanes(self.win.lanes)
        self.win._select_ribbon_tool('manual_lanes')
        self.win.resize(1000, 700)
        self.win.show()
        self.app.processEvents()

    def tearDown(self):
        self.win._saved_snapshot = self.win._project_state_snapshot()
        self.win.close()
        self.app.processEvents()
        self.temp.cleanup()

    def test_profile_collapse_gives_image_more_space_and_survives_tool_switch(self):
        self.assertTrue(self.win.profile_section.isVisible())
        self.assertFalse(self.win.profile.isVisible())
        height = self.win.gel.height()
        self.win.profile_toggle.click()
        self.app.processEvents()
        self.assertTrue(self.win.profile.isVisible())
        self.assertLess(self.win.gel.height(), height)
        self.win._select_ribbon_tool('bow')
        self.assertFalse(self.win.profile_section.isVisible())
        self.win._select_ribbon_tool('manual_lanes')
        self.assertTrue(self.win.profile.isVisible())
        second = Analyzer()
        try:
            self.assertFalse(second.profile_toggle.isChecked())
            self.assertFalse(second.profile.isVisible())
        finally:
            second._saved_snapshot = second._project_state_snapshot()
            second.close()

    def test_optional_settings_expand_without_running_detection_or_losing_values(self):
        self.win._select_ribbon_tool('marker')
        self.assertTrue(self.win.sp_prom.isVisible())
        self.assertFalse(self.win.sl_band_thresh.isVisible())
        self.assertFalse(self.win.combo_band_style.isVisible())
        with patch.object(self.win, 'run_analysis') as analyze:
            self.win.band_settings_toggle.click()
            self.win.lane_style_toggle.click()
            self.app.processEvents()
            self.assertTrue(self.win.sl_band_thresh.isVisible())
            self.assertTrue(self.win.combo_band_style.isVisible())
            self.win.sl_band_thresh.setValue(55)
            self.win._select_ribbon_tool('lane_list')
            self.win._select_ribbon_tool('marker')
            self.assertEqual(self.win.sl_band_thresh.value(), 55)
            self.assertTrue(self.win.sl_band_thresh.isVisible())
            analyze.assert_not_called()

    def test_focus_view_leaves_unselected_image_untinted_and_export_unchanged(self):
        gel = self.win.gel
        before = render_export(self.source, self.win.lanes, DEFAULT_OPTIONS).tobytes()
        def interior():
            gel.repaint()
            return QColor(gel.grab().toImage().pixel(round(gel._ix_to_wx(35)),
                                                    round(gel._iy_to_wy(80)))).getRgb()[:3]
        self.assertEqual(interior(), (138, 150, 160))
        self.win.chk_focus_overlay.setChecked(False)
        self.assertNotEqual(interior(), (138, 150, 160))
        self.assertFalse(gel.focus_overlay)
        self.win.chk_focus_overlay.setChecked(True)
        self.assertEqual(interior(), (138, 150, 160))
        self.assertEqual(render_export(self.source, self.win.lanes, DEFAULT_OPTIONS).tobytes(), before)

    def test_all_band_edges_visible_without_selection_in_focus_view(self):
        gel = self.win.gel
        gel.focus_overlay = True
        gel.show_guides = False
        gel.selected_lane = None
        for style in ('area', 'line'):
            gel.band_display_style = style
            for lane in self.win.lanes:
                lane.peaks = [60]
                lane.peak_bounds = [(50, 70)]
            for selected in (None, self.win.lanes[0]):
                gel.selected_lane = selected
                gel.repaint()
                rendered = gel.grab().toImage()
                for lane in self.win.lanes:
                    x = round(gel._ix_to_wx((lane.x1 + lane.x2) / 2))
                    y = round(gel._iy_to_wy(60 if style == 'line' else 50))
                    colors = [QColor(rendered.pixel(x, y + dy)).getRgb()[:3] for dy in (-1, 0, 1)]
                    self.assertTrue(any(color != (138, 150, 160) for color in colors))

    def test_lane_palette_starts_with_warm_color(self):
        first = LANE_PALETTE[0]
        self.assertGreater(first.red(), 200)
        self.assertGreater(first.red(), first.blue() + 100)

    def test_selected_lane_border_and_band_roles_distinct_on_blue_gel(self):
        self.win._orig = Image.new('RGB', (160, 120), (100, 145, 205))
        self.win._after_load('blue.png')
        lane = Lane(0, 20, 70)
        lane.peaks = [45]
        lane.peak_bounds = [(30, 60)]
        self.win.lanes = [lane]
        gel = self.win.gel
        gel.set_lanes(self.win.lanes)
        gel.focus_overlay = True
        gel.show_guides = False
        gel.band_display_style = 'area'
        gel.selected_lane = lane
        self.win._select_ribbon_tool('lane_list')
        gel.repaint()
        rendered = gel.grab().toImage()

        bx = round(gel._ix_to_wx(lane.x1))
        by = round(gel._iy_to_wy(90))
        border_rgb = QColor(rendered.pixel(bx, by)).getRgb()[:3]
        self.assertGreater(border_rgb[0], 200)
        self.assertGreater(border_rgb[1], 200)
        self.assertGreater(border_rgb[2], 200)

        mx = round(gel._ix_to_wx(45))
        top_y = round(gel._iy_to_wy(30))
        top_rgb = max((QColor(rendered.pixel(mx, top_y + dy)).getRgb()[:3] for dy in (-1, 0, 1)),
                      key=lambda c: c[0] - c[2])
        self.assertGreater(top_rgb[0], 190)
        self.assertGreater(top_rgb[1], 140)
        self.assertLess(top_rgb[2], 150)

        inside_rgb = QColor(rendered.pixel(mx, round(gel._iy_to_wy(45)))).getRgb()[:3]
        gap_rgb = QColor(rendered.pixel(mx, round(gel._iy_to_wy(90)))).getRgb()[:3]
        self.assertGreater(inside_rgb[0], gap_rgb[0] + 10)
        self.assertLess(inside_rgb[2], gap_rgb[2] - 10)

        bot_y = round(gel._iy_to_wy(60))
        bot_found = False
        for dx in range(-8, 9):
            for dy in (-1, 0, 1):
                c = QColor(rendered.pixel(mx + dx, bot_y + dy)).getRgb()[:3]
                if c[0] > gap_rgb[0] + 25 and c[2] < gap_rgb[2] - 25:
                    bot_found = True
                    break
            if bot_found:
                break
        self.assertTrue(bot_found)

    def test_marker_editor_peak_lines_high_contrast_on_blue_gel(self):
        self.win._orig = Image.new('RGB', (160, 120), (100, 145, 205))
        self.win._after_load('blue.png')
        self.win._analysis_stale = False
        lane = Lane(0, 20, 70)
        lane.peaks = [45, 85]
        lane.peak_bounds = [(30, 60), (75, 95)]
        self.win.lanes = [lane]
        gel = self.win.gel
        gel.set_lanes(self.win.lanes)
        gel.focus_overlay = True
        gel.show_guides = False
        gel.selected_lane = lane
        preset = {'name': 'Test Ladder', 'mw': [100, 50]}
        self.win._open_marker_editor(lane, preset)
        editor = gel.marker_editor
        try:
            self.app.processEvents()
            gel.repaint()
            rendered = gel.grab().toImage()
            mx = round(gel._ix_to_wx(45))
            py = round(gel._iy_to_wy(45))
            non_anchor_rgb = max((QColor(rendered.pixel(mx, py + dy)).getRgb()[:3] for dy in (-1, 0, 1)),
                                 key=lambda c: sum(c))
            self.assertGreater(non_anchor_rgb[0], 210)
            self.assertGreater(non_anchor_rgb[1], 210)
            self.assertGreater(non_anchor_rgb[2], 210)

            editor.align(0)
            self.app.processEvents()
            gel.repaint()
            rendered = gel.grab().toImage()
            anchor_rgb = max((QColor(rendered.pixel(mx, py + dy)).getRgb()[:3] for dy in (-1, 0, 1)),
                             key=lambda c: c[0] - c[1])
            self.assertGreater(anchor_rgb[0], 200)
            self.assertLess(anchor_rgb[1], 140)
            self.assertLess(anchor_rgb[2], 140)
        finally:
            self.win._close_marker_editor()

    def test_sensitivity_is_integer_and_decimal_inputs_strip_trailing_zeros(self):
        from PyQt5.QtWidgets import QSpinBox
        self.assertIsInstance(self.win.sp_prom, QSpinBox)
        self.assertEqual(self.win.sp_prom.text(), '50')
        snapshot = self.win._current_document_snapshot()
        snapshot['analysis_params']['band_sensitivity'] = 50.4
        self.win._apply_document_snapshot(snapshot)
        self.assertEqual(self.win.sp_prom.value(), 50)
        self.assertEqual(self.win.sp_prom.text(), '50')

        self.assertEqual(self.win.quant_amount.text(), '0 μg')
        self.win.quant_amount.setValue(1.0)
        self.assertEqual(self.win.quant_amount.text(), '1 μg')
        self.win.bsa_concentration.setValue(2.0)
        self.assertEqual(self.win.bsa_concentration.text(), '2')
        self.win.bsa_concentration.setValue(0.125)
        self.assertEqual(self.win.bsa_concentration.text(), '0.125')

        self.win._analysis_stale = False
        lane = self.win.lanes[0]
        lane.peaks = [45, 85]
        lane.peak_bounds = [(30, 60), (75, 95)]
        self.win._open_marker_editor(lane, {'name': 'Test Ladder', 'mw': [70, 14.4]})
        editor = self.win.gel.marker_editor
        try:
            self.assertEqual(editor.spins[0].text(), '70')
            self.assertEqual(editor.spins[1].text(), '14.4')
        finally:
            self.win._close_marker_editor()


if __name__ == '__main__':
    unittest.main()
