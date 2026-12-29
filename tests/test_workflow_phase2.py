import csv
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PIL import Image
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtWidgets import QApplication, QPushButton

from bandwagon.app import Analyzer
from bandwagon.export_dialog import DEFAULT_OPTIONS, render_export
from bandwagon.i18n import tr
from bandwagon.models import Lane


class WorkflowPhase2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch('bandwagon.fileio._save_recent_files'))
        self.win = Analyzer()
        self.enterContext(patch.object(self.win, '_warn', side_effect=lambda title, message: self.fail(f'{title}: {message}')))
        pixels = np.full((160, 240), 230, dtype=np.uint8)
        for index, x in enumerate((10, 90, 170)):
            for y in (30, 70, 110):
                pixels[y:y + 5, x:x + 50] = 25 + index * 40
        self.win._orig = Image.fromarray(pixels).convert('RGB')
        self.win._after_load('phase2.png')
        self.win.lanes = [Lane(i, x, x + 49) for i, x in enumerate((10, 90, 170))]
        self.win._commit_lanes()
        self.assertTrue(self.win.run_analysis())
        for row in range(3):
            self.win.quant_lane_combo.setCurrentIndex(row)
            self.win._choose_quant_band(1)

    def tearDown(self):
        self.win._cancel_crop(); self.win._clear_corners()
        self.win._saved_snapshot = self.win._project_state_snapshot()
        self.win.close(); self.win.deleteLater(); self.app.processEvents()

    def pending_choice(self, key):
        class ChoiceBox:
            def __init__(self): self.buttons = []; self.selected = None
            def addButton(self, text, role):
                button = QPushButton(text); self.buttons.append(button); return button
            def setStandardButtons(self, buttons): pass
            def exec_(self):
                self.selected = next(button for button in self.buttons if button.text() == tr(key))
            def clickedButton(self): return self.selected
        return patch.object(self.win, '_box', return_value=ChoiceBox())

    def assign_bsa(self, index, amount):
        self.win.quant_lane_combo.setCurrentIndex(index)
        self.win.bsa_concentration.setValue(amount)
        self.win.bsa_load.setValue(1)
        self.win.quant_apply.click()

    def test_quant_assign_remove_undo_and_redo_recalculate_without_detection(self):
        self.win._select_ribbon_tool('quant')
        volumes = [lane.peak_volume.copy() for lane in self.win.lanes]
        with patch.object(self.win, 'run_analysis') as detect:
            self.assign_bsa(0, 2)
            self.assign_bsa(1, 1)
            self.assertIsNotNone(self.win.std_view._xy)
            self.assertIn(self.win.lanes[2].name, self.win.std_label.text())
            self.win.quant_remove.click()
            self.assertIsNone(self.win.std_view._xy)
            self.win._undo()
            self.assertEqual(self.win.lanes[1].kind, 'bsa')
            self.assertIsNotNone(self.win.std_view._xy)
            self.win._redo()
            self.assertEqual(self.win.lanes[1].kind, 'sample')
            self.assertIsNone(self.win.std_view._xy)
            detect.assert_not_called()
        for lane, expected in zip(self.win.lanes, volumes):
            np.testing.assert_array_equal(lane.peak_volume, expected)

    def test_quant_selection_tracks_preview_and_protects_marker(self):
        self.win.lanes[0].kind = 'marker'; self.win.lanes[0].marker_mw = [100, 50, 25]
        self.win._commit_lanes()
        self.win._select_ribbon_tool('quant')
        self.win._on_gel_lane_selected(self.win.lanes[2])
        self.assertEqual(self.win.quant_lane_combo.currentIndex(), 2)
        self.win.quant_lane_combo.setCurrentIndex(0)
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[0])
        self.assertFalse(self.win.quant_apply.isEnabled())
        self.assertFalse(self.win.quant_remove.isEnabled())
        self.win._set_quant_standard(True)
        self.assertEqual(self.win.lanes[0].kind, 'marker')
        self.assertEqual(self.win.lanes[0].marker_mw, [100, 50, 25])
        self.win.workflow_next.click()
        self.assertEqual(self.win._active_tool, 'results')

    def test_identical_standard_volumes_or_amounts_do_not_raise_or_keep_old_fit(self):
        self.assertEqual(self.win.quant_method.currentData(), 'peak_area')
        self.assertEqual(self.win._selected_volume(self.win.lanes[0]), self.win.lanes[0].peak_area[0])
        self.win.quant_method.setCurrentIndex(1)
        self.assertEqual(self.win._selected_volume(self.win.lanes[0]), self.win.lanes[0].peak_volume[0])
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        self.assertIsNotNone(self.win.std_view._xy)
        self.win.lanes[1].peak_volume = self.win.lanes[0].peak_volume.copy()
        self.win._compute_std()
        self.assertIsNone(self.win.std_view._xy)
        self.assertEqual(self.win.std_label.text(), tr('quant_invalid_standards'))
        self.win.lanes[1].peak_volume *= .5
        self.win.lanes[1].bsa_amount = 2
        self.win._compute_std()
        self.assertIsNone(self.win.std_view._xy)

    def test_bsa_calibration_recovers_mass_and_rejects_extrapolation(self):
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        for lane, value in zip(self.win.lanes, (210., 110., 160.)):
            lane.peak_area = np.full(len(lane.peaks), value)
        self.win._compute_std()
        self.assertIn('1.50 μg', self.win.std_label.text())
        self.win.lanes[2].peak_area[:] = 250
        self.win._compute_std()
        self.assertIn(tr('quant_outside'), self.win.std_label.text())
        self.win.lanes[0].peak_area[:] = 50
        self.win._compute_std()
        self.assertIsNone(self.win.std_view._xy)
        self.assertEqual(self.win.std_label.text(), tr('quant_nonpositive'))

    def test_peak_area_options_persist_and_do_not_change_detection_or_raw_signal(self):
        w = self.win
        before = [(l.peaks.copy(), l.peak_volume.copy()) for l in w.lanes]
        w.peak_area_method.setCurrentIndex(w.peak_area_method.findData('lorentzian'))
        w.peak_fit_loss.setCurrentIndex(w.peak_fit_loss.findData('soft_l1'))
        w.peak_fit_spins['center_shift'].setValue(2.5)
        w.peak_fit_spins['max_width'].setValue(8)
        w.peak_fit_spins['robust_percent'].setValue(14)
        self.assertTrue(w._analysis_stale)
        self.assertTrue(w.run_analysis())
        for lane, (peaks, raw) in zip(w.lanes, before):
            np.testing.assert_array_equal(lane.peaks, peaks)
            np.testing.assert_array_equal(lane.peak_volume, raw)
        settings = w._capture_peak_area_settings()
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'fit.bandwagon')
            self.assertTrue(w._write_project_file(path))
            w.peak_area_method.setCurrentIndex(0)
            self.assertTrue(w.open_project(path))
        self.assertEqual(w._capture_peak_area_settings(), settings)

    def test_canvas_bsa_review_requires_confirmation_and_excludes_unconfirmed_sample(self):
        w = self.win
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        for lane in w.lanes:
            lane.quant_peak_y = None
        w._commit_lanes()
        w._select_ribbon_tool('quant')
        w._on_gel_band_selected(w.lanes[0], 0)
        self.assertEqual(len(w._quant_candidates), 2)
        self.assertEqual(len(w.gel.quant_candidates), 2)
        self.assertEqual(w.std_label.text(), tr('quant_review_pending'))
        self.assertIsNotNone(w.profile._quant_band)
        self.assertIsNone(w.lanes[0].quant_peak_y)
        w.quant_confirm.click()
        self.assertTrue(all(l.quant_peak_y == l.peaks[0] for l in w.lanes[:2]))
        self.assertIsNotNone(w.std_view._xy)
        sample = w.lanes[2]
        sample.peaks = sample.peaks[:1]
        sample.peak_area = sample.peak_area[:1]
        self.assertIsNone(w._selected_volume(sample))
        self.assertEqual(w._quant_band_state(sample), 'quant_single_candidate')
        sample.peaks = np.array([])
        self.assertEqual(w._quant_band_state(sample), 'quant_no_band')

    def test_legacy_standard_retains_mass_without_inventing_inputs(self):
        w = self.win
        lane = w.lanes[0]
        lane.kind = 'bsa'; lane.bsa_amount = 10
        w._commit_lanes()
        w.quant_lane_combo.setCurrentIndex(0)
        self.assertEqual(w.quant_amount.value(), 10)
        self.assertEqual(w.bsa_concentration.text(), tr('quant_unrecorded'))
        self.assertEqual(w.bsa_load.text(), tr('quant_unrecorded'))
        self.assertFalse(w.quant_apply.isEnabled())

    def test_quant_review_fits_at_minimum_window_size(self):
        w = self.win
        w.lanes[0].name = 'Concentrated sample with a long name ' * 4
        w._select_ribbon_tool('quant')
        w.resize(900, 620); w.show()
        self.app.processEvents()
        scroll = w.tabs.currentWidget()
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
        self.assertLessEqual(w.quant_review.width(), scroll.viewport().width())
        w.quant_sample_box.setChecked(True)
        self.app.processEvents()
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)

    def test_quant_result_card_at_top_and_review_table_shows_estimates(self):
        w = self.win
        w._select_ribbon_tool('quant')
        w.resize(1000, 700); w.show()
        self.app.processEvents()
        scroll = w.tabs.currentWidget()
        card_y = w.quant_result_card.mapTo(w, QPoint(0, 0)).y()
        self.assertLess(card_y, scroll.viewport().mapTo(w, QPoint(0, 0)).y())
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        self.app.processEvents()
        self.assertEqual(w.quant_result_card.mapTo(w, QPoint(0, 0)).y(), card_y)
        self.assertFalse(w.std_view.isVisible())
        self.assertFalse(w.quant_copy_result.isEnabled())
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        for lane, value in zip(w.lanes, (210., 110., 160.)):
            lane.peak_area = np.full(len(lane.peaks), value)
        w._compute_std()
        self.app.processEvents()
        self.assertTrue(w.std_view.isVisible())
        self.assertTrue(w.quant_copy_result.isEnabled())
        self.assertIn('(AU)', w.quant_review.horizontalHeaderItem(2).text())
        self.assertEqual(w.std_view.x_label, tr('std_xaxis_conc'))
        self.assertEqual(w.std_view.y_label, tr('std_yaxis_signal'))
        self.assertEqual(len(w.std_view._samples), 1)
        self.assertAlmostEqual(w.std_view._samples[0][0], 1.5)
        self.assertAlmostEqual(w.std_view._samples[0][1], 160.0)
        self.assertEqual(w.std_view._samples[0][2], w.lanes[2].name)
        sample_row = next(r for r in range(w.quant_review.rowCount())
                          if w.quant_review.item(r, 0).data(Qt.UserRole) is w.lanes[2])
        self.assertIn('1.50 μg', w.quant_review.item(sample_row, 3).text())
        w.quant_lane_combo.setCurrentIndex(2)
        self.app.processEvents()
        self.assertTrue(w.quant_sample_box.isVisible())
        self.assertLess(w.quant_sample_box.mapTo(w, QPoint(0, 0)).y(),
                        w.bsa_concentration.mapTo(w, QPoint(0, 0)).y())
        w.quant_load.setValue(5); w.quant_dilution.setValue(10)
        w._save_quant_sample_inputs()
        self.assertTrue(w.quant_review.item(sample_row, 3).text().startswith('3 mg/mL'))

    def test_std_curve_clips_steep_negative_fit_line(self):
        from PyQt5.QtGui import QColor
        view = self.win.std_view
        view.resize(340, 165)
        view.metric_label = 'ImageJ Measure · RawIntDen'
        view.set_fit([100.0, 200.0, 300.0, 900.0], [1.0, 2.0, 4.0, 0.5], -0.05, 18.0, 0.1364)
        view.show()
        self.app.processEvents()
        img = view.grab().toImage()
        # Bottom strip (below plot axis) must not contain cyan regression line pixels.
        for y in range(img.height() - 18, img.height()):
            for x in range(img.width()):
                c = QColor(img.pixel(x, y))
                self.assertFalse(c.red() < 120 and c.green() > 180 and c.blue() > 230,
                                 f'Cyan line leaked to ({x}, {y}): {c.getRgb()[:3]}')

    def test_quant_load_ribbon_equal_volume_and_per_lane_editing(self):
        w = self.win
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        for lane, value in zip(w.lanes, (210., 110., 160.)):
            lane.peak_area = np.full(len(lane.peaks), value)
        w.lanes[2].quant_load = None
        w.lanes[2].quant_dilution = None
        w._select_ribbon_tool('quant_load')
        w.resize(900, 620); w.show()
        self.app.processEvents()
        scroll = w.tabs.currentWidget()
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
        w.sp_equal_load.setValue(10.0)
        w.chk_equal_load.setChecked(True)
        self.app.processEvents()
        self.assertEqual(w.lanes[0].bsa_load, 10.0)
        self.assertEqual(w.lanes[1].bsa_load, 10.0)
        self.assertEqual(w.lanes[2].quant_load, 10.0)
        self.assertEqual(w.lanes[2].quant_dilution, 1.0)
        self.assertEqual(w.lanes[0].bsa_amount, 20.0)
        self.assertEqual(w.lanes[1].bsa_amount, 10.0)
        self.assertIn('mg/mL', w.std_label.text())
        self.assertFalse(w.load_table.cellWidget(0, 1).isEnabled())

        # Unchecking unlocks per-lane volumes and recalculates on commit.
        w.chk_equal_load.setChecked(False)
        self.app.processEvents()
        vol_spin = w.load_table.cellWidget(2, 1)
        fac_spin = w.load_table.cellWidget(2, 2)
        self.assertTrue(vol_spin.isEnabled())
        vol_spin.setValue(5.0)
        fac_spin.setValue(10.0)
        w._commit_load_table()
        self.assertEqual(w.lanes[2].quant_load, 5.0)
        self.assertEqual(w.lanes[2].quant_dilution, 10.0)
        self.assertIn(tr('quant_stock_conc', conc=30), w.std_label.text())

    def test_single_band_bsa_auto_confirms_and_one_click_button(self):
        w = self.win
        for lane, value in zip(w.lanes, (210., 110., 160.)):
            lane.peaks = lane.peaks[:1]
            lane.peak_bounds = lane.peak_bounds[:1]
            lane.peak_area = np.array([value])
            lane.peak_volume = np.array([value])
            lane.quant_peak_y = None
        w._select_ribbon_tool('quant')
        w.resize(1000, 700); w.show()
        self.assign_bsa(0, 2)
        self.assertEqual(w.lanes[0].quant_peak_y, int(w.lanes[0].peaks[0]))
        self.assign_bsa(1, 1)
        self.assertEqual(w.lanes[1].quant_peak_y, int(w.lanes[1].peaks[0]))
        self.assertTrue(w.std_view.isVisible())
        self.assertFalse(w.quant_confirm_single_bsa.isVisible())

        # Simulate already-saved project with unconfirmed single-band BSA lanes.
        for lane in w.lanes[:2]:
            lane.quant_peak_y = None
        w._compute_std()
        self.app.processEvents()
        self.assertFalse(w.std_view.isVisible())
        self.assertTrue(w.quant_confirm_single_bsa.isVisible())
        self.assertIn('2', w.quant_confirm_single_bsa.text())

        w.quant_confirm_single_bsa.click()
        self.app.processEvents()
        self.assertTrue(all(l.quant_peak_y == int(l.peaks[0]) for l in w.lanes[:2]))
        self.assertTrue(w.std_view.isVisible())
        self.assertFalse(w.quant_confirm_single_bsa.isVisible())
        w.lanes[2].quant_peak_y = int(w.lanes[2].peaks[0])
        w._compute_std()
        self.assertIn('1.50 μg', w.std_label.text())

    def test_sample_stock_result_requires_explicit_inputs(self):
        w = self.win
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        for lane, value in zip(w.lanes, (210., 110., 160.)):
            lane.peak_area = np.full(len(lane.peaks), value)
        w.quant_lane_combo.setCurrentIndex(2)
        w.quant_load.setValue(5)
        w._save_quant_sample_inputs()
        sample_section = w.std_label.text().split(tr('std_sample_est_header'))[1]
        self.assertNotIn('mg/mL', sample_section)
        w.quant_dilution.setValue(10); w.quant_group.setText('SEC')
        w._save_quant_sample_inputs()
        self.assertIn(tr('quant_stock_conc', conc=3), w.std_label.text())
        self.assertEqual(Lane.from_dict(w.lanes[2].to_dict()).quant_group, 'SEC')

    def test_zero_amount_blank_standard_remains_supported(self):
        self.assign_bsa(0, 1); self.assign_bsa(1, 0)
        self.assertEqual(self.win.lanes[1].bsa_amount, 0)
        self.assertIsNotNone(self.win.std_view._xy)
        self.win._on_gel_lane_selected(self.win.lanes[1])
        self.assertEqual(self.win.quant_amount.value(), 0)

    def test_removed_standard_keeps_preview_and_reapplied_mass_in_sync(self):
        w = self.win
        w.quant_lane_combo.setCurrentIndex(0)
        w.bsa_concentration.setValue(2); w.bsa_load.setValue(3); w.quant_apply.click()
        w.quant_remove.click()
        w.quant_lane_combo.setCurrentIndex(1); w.quant_lane_combo.setCurrentIndex(0)
        self.assertEqual(w.quant_amount.value(), 6)
        w.quant_apply.click()
        self.assertEqual(w.lanes[0].bsa_amount, w.quant_amount.value())

    def test_missing_standard_blocks_fit_until_removed(self):
        w = self.win
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        self.assertIsNotNone(w.std_view._xy)
        self.assign_bsa(2, 3)
        lane = w.lanes[2]
        lane.peaks = lane.peak_area = lane.peak_volume = np.array([])
        w._compute_std()
        self.assertIsNone(w.std_view._xy)
        self.assertEqual(w.std_label.text(), tr('quant_missing_standard', lanes=lane.name))
        w.quant_remove.click()
        self.assertIsNotNone(w.std_view._xy)

    def test_stale_results_allow_image_copy_but_block_other_output(self):
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        self.win.sp_prom.setValue(80)
        self.assertTrue(self.win._analysis_stale)
        self.assertIsNone(self.win.std_view._xy)
        with patch.object(self.win, '_export_options', return_value=None) as options, \
                patch('bandwagon.fileio.QFileDialog.getSaveFileName') as destination, \
                patch('bandwagon.fileio.copy_pil_image_to_clipboard') as clipboard:
            self.win.copy_image()
            options.assert_called_once()
            for output in (self.win.save_image, self.win.export_csv):
                output()
                self.assertEqual(self.win._active_tool, 'marker')
            destination.assert_not_called(); clipboard.assert_not_called()

    def test_stale_image_copy_masks_band_and_mw_even_if_options_request_them(self):
        self.win.sp_prom.setValue(80)
        self.assertTrue(self.win._analysis_stale)
        selected = dict(DEFAULT_OPTIONS, photo=True, border=True, annotation=True,
                        bands=True, marker_mw=True, lane_mw=True)
        with patch.object(self.win, '_export_options', return_value=selected), \
                patch('bandwagon.fileio.render_export', return_value=self.win._orig) as render, \
                patch('bandwagon.fileio.copy_pil_image_to_clipboard') as clipboard:
            self.win.copy_image()
        options = render.call_args.args[2]
        self.assertTrue(options['photo']); self.assertTrue(options['border']); self.assertTrue(options['annotation'])
        self.assertFalse(options['bands']); self.assertFalse(options['marker_mw']); self.assertFalse(options['lane_mw'])
        clipboard.assert_called_once()

    def test_save_and_copy_cancel_keep_pending_crop(self):
        self.win._select_ribbon_tool('crop')
        rect = (20, 20, 210, 140)
        self.win.gel.crop_rect = rect; self.win.gel._crop_fresh = False
        with self.pending_choice('btn_cancel'), \
                patch.object(self.win, '_export_options') as options, \
                patch.object(self.win, '_write_project_file') as write:
            self.win._current_project_path = 'unused.bandwagon'
            self.win.copy_image(); self.win.save_project()
            options.assert_not_called(); write.assert_not_called()
        self.assertEqual(self.win.gel.crop_rect, rect)
        self.assertEqual(self.win._orig.size, (240, 160))

    def test_partial_perspective_selection_cannot_be_applied_on_output(self):
        self.win._select_ribbon_tool('crop'); self.win._enter_manual_corner_mode()
        self.win.gel.corners = [(10., 10.), (220., 10.)]
        with self.pending_choice('workflow_apply_continue'):
            self.assertFalse(self.win._prepare_output())
        self.assertEqual(self.win._active_tool, 'crop')
        self.assertEqual(len(self.win.gel.corners), 2)
        with self.pending_choice('workflow_discard_continue'):
            self.assertTrue(self.win._prepare_output())
        self.assertFalse(self.win.gel.corners)

    def test_project_resumes_quant_selection_and_preserves_values_and_export_pixels(self):
        self.win.quant_method.setCurrentIndex(1)
        self.win.lanes[2].kind = 'marker'; self.win.lanes[2].marker_mw = [100, 50, 25]
        self.win._commit_lanes()
        self.win._select_ribbon_tool('quant')
        self.assign_bsa(0, 2); self.assign_bsa(1, 1)
        expected = [[lane.peaks.tolist(), lane.peak_volume.tolist(), lane.mw] for lane in self.win.lanes]
        rendered = render_export(self.win._display, self.win.lanes, DEFAULT_OPTIONS).tobytes()
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'resume.bandwagon')
            self.assertTrue(self.win._write_project_file(path))
            self.win.quant_method.setCurrentIndex(0)
            self.assertTrue(self.win.open_project(path))
        self.assertEqual(self.win.quant_method.currentData(), 'raw')
        self.assertEqual(self.win._active_tool, 'quant')
        self.assertEqual(self.win.quant_lane_combo.currentIndex(), 1)
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[1])
        self.assertIsNotNone(self.win.std_view._xy)
        self.assertEqual([[lane.peaks.tolist(), lane.peak_volume.tolist(), lane.mw] for lane in self.win.lanes], expected)
        self.assertEqual(render_export(self.win._display, self.win.lanes, DEFAULT_OPTIONS).tobytes(), rendered)
        self.assertEqual(self.win._project_state_snapshot(), self.win._saved_snapshot)

    def test_stale_project_resumes_at_detection_without_silent_reanalysis(self):
        self.win._select_ribbon_tool('results'); self.win.sp_dist.setValue(8)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'stale.bandwagon')
            self.assertTrue(self.win._write_project_file(path))
            with patch.object(self.win, 'run_analysis') as detect:
                self.assertTrue(self.win.open_project(path))
                detect.assert_not_called()
        self.assertTrue(self.win._analysis_stale)
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertFalse(self.win.workflow_next.isEnabled())

    def test_prepared_marker_preset_survives_project_on_another_computer(self):
        preset = {'name': 'Project-only marker', 'mw': [100, 50, 25]}
        self.win._select_ribbon_tool('marker')
        self.win.marker_preset_combo.addItem(preset['name'], preset)
        self.win.marker_preset_combo.setCurrentIndex(self.win.marker_preset_combo.count() - 1)
        self.win.sp_marker_lane.setValue(2)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'prepared.bandwagon')
            self.assertTrue(self.win._write_project_file(path))
            with patch('bandwagon.lanes.load_marker_presets', return_value=[]):
                self.win._update_marker_presets()
                self.assertTrue(self.win.open_project(path))
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertEqual(self.win.marker_preset_combo.currentData(), preset)
        self.assertTrue(self.win._prepared_marker_pending)
        self.assertEqual(self.win.sp_marker_lane.value(), 2)
        self.assertTrue(self.win.run_analysis())
        self.assertEqual(self.win.lanes[1].marker_mw, preset['mw'])

    def test_only_marker_preparation_not_navigation_marks_project_dirty(self):
        before = self.win._project_state_snapshot()
        self.win._select_ribbon_tool('quant')
        self.win._on_gel_lane_selected(self.win.lanes[2])
        self.assertEqual(self.win._project_state_snapshot(), before)
        preset = {'name': 'Prepared marker', 'mw': [100, 50, 25]}
        self.win.marker_preset_combo.addItem(preset['name'], preset)
        self.win.marker_preset_combo.setCurrentIndex(self.win.marker_preset_combo.count() - 1)
        self.assertNotEqual(self.win._project_state_snapshot(), before)

    def test_legacy_project_chooses_results_and_malformed_workflow_is_ignored(self):
        for workflow in (None, {'tool': ['invalid'], 'selected_lane': 'bad', 'marker_number': 'bad'}):
            with self.subTest(workflow=workflow), tempfile.TemporaryDirectory() as folder:
                path = str(Path(folder) / 'legacy.bandwagon')
                metadata = self.win._capture_project_metadata()
                metadata.pop('workflow', None)
                if workflow is not None: metadata['workflow'] = workflow
                image = io.BytesIO(); self.win._orig.save(image, 'PNG')
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr('project.json', json.dumps(metadata))
                    archive.writestr('image.png', image.getvalue())
                self.assertTrue(self.win.open_project(path))
                self.assertEqual(self.win._active_tool, 'results')

    def test_csv_cancel_and_image_cancel_do_not_modify_analysis(self):
        expected = self.win._project_state_snapshot()
        with patch.object(self.win, '_export_options', return_value=None), \
                patch('bandwagon.fileio.QFileDialog.getSaveFileName', return_value=('', '')):
            self.win.copy_image(); self.win.save_image(); self.win.export_csv()
        self.assertEqual(self.win._project_state_snapshot(), expected)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'results.csv')
            with patch('bandwagon.fileio.QFileDialog.getSaveFileName', return_value=(path, 'CSV')):
                self.win.export_csv()
            with open(path, encoding='utf-8-sig', newline='') as source:
                rows = list(csv.reader(source))
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[1][0], self.win.lanes[0].name)
            self.assertEqual(float(rows[1][-1]), round(self.win.lanes[0].peak_volume[0], 1))

    def test_western_entry_uses_same_actions_and_import_keeps_occupied_window(self):
        self.assertIs(self.win.ribbon_strips[0].buttons['western'].menu(), self.win.m_western)
        with patch('bandwagon.fileio.QFileDialog.getOpenFileName', return_value=('test.bwcomposite', '')), \
                patch.object(self.win, '_open_path_here_or_new_window') as open_file:
            self.win.import_composite()
            open_file.assert_called_once_with('test.bwcomposite')
        with patch.object(self.win, '_add_recent_file'), patch.object(self.win, 'import_composite') as load, \
                patch.object(self.win, '_show_composite_studio_window') as studio:
            self.win.open_path_smart('test.bwcomposite')
            load.assert_called_once_with('test.bwcomposite'); studio.assert_not_called()

    def test_copy_and_saved_image_use_identical_rendering(self):
        captured = []
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'export.png')
            with patch.object(self.win, '_export_options', return_value=dict(DEFAULT_OPTIONS)), \
                    patch('bandwagon.fileio.copy_pil_image_to_clipboard', side_effect=lambda image, cb: captured.append(image.copy())), \
                    patch('bandwagon.fileio.QFileDialog.getSaveFileName', return_value=(path, 'PNG')):
                self.win.copy_image(); self.win.save_image()
            with Image.open(path) as saved:
                self.assertEqual(saved.size, captured[0].size)
                self.assertEqual(saved.tobytes(), captured[0].tobytes())

    def test_western_import_really_opens_new_window_and_keeps_uv_signal(self):
        from bandwagon.composite import export_composite
        before = self.win._project_state_snapshot()
        previous = set(Analyzer._open_windows)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'new.bwcomposite')
            gray = np.full((80, 90), 123, dtype=np.uint8)
            export_composite(path, Image.new('RGB', (90, 80), 'blue'), gray)
            try:
                with patch('bandwagon.fileio.QFileDialog.getOpenFileName', return_value=(path, '')), \
                        patch('bandwagon.fileio._save_recent_files'):
                    self.win.import_composite()
                opened = [win for win in Analyzer._open_windows if win not in previous]
                self.assertEqual(len(opened), 1)
                np.testing.assert_array_equal(opened[0]._gray_orig, gray)
                self.assertEqual(opened[0]._active_tool, 'rotate')
                self.assertEqual(self.win._project_state_snapshot(), before)
            finally:
                for win in list(Analyzer._open_windows):
                    if win not in previous:
                        win._saved_snapshot = win._project_state_snapshot(); win.close()


if __name__ == '__main__':
    unittest.main()
