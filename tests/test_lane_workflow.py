import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PIL import Image
from PyQt5.QtWidgets import QApplication

from bandwagon.app import Analyzer
from bandwagon.i18n import tr
from bandwagon.models import Lane


class LaneWorkflowTest(unittest.TestCase):
    def test_clipped_marker_anchor_on_preview_and_table(self):
        from PyQt5.QtCore import QPoint, Qt
        from PyQt5.QtTest import QTest
        w = self.win
        w._auto_lanes()
        w.run_analysis()
        w._select_ribbon_tool('marker')
        w.resize(900,620)
        w.show()
        self.app.processEvents()
        lane = w.lanes[0]
        preset = {'name':'Clipped', 'mw':[180,130,95,70,56,43]}
        w._open_marker_editor(lane,preset)
        editor = w.gel.marker_editor
        self.app.processEvents()
        self.assertFalse(editor.isWindow())
        self.assertEqual(editor.reference.currentData(),70)
        self.assertEqual(editor.table.horizontalScrollBar().maximum(),0)
        p = QPoint(round(w.gel._ix_to_wx((lane.x1+lane.x2)/2)),round(w.gel._iy_to_wy(lane.peaks[1])))
        QTest.mouseClick(w.gel,Qt.LeftButton,pos=p)
        self.assertEqual(editor.values(), [95,70,56])
        self.assertFalse(lane.marker_mw)
        QTest.mouseClick(editor.table.viewport(),Qt.LeftButton,
                         pos=editor.table.visualRect(editor.table.model().index(0,0)).center())
        self.assertEqual(editor.values(), [70,56,43])
        editor.shift(1)
        editor.spins[2].setValue(43)
        editor.apply.click()
        self.assertEqual(w.lanes[0].marker_mw,[95,70,43])
        self.assertTrue(w.lanes[1].mw)
        w._open_marker_editor(w.lanes[0])
        self.assertEqual(w.gel.marker_editor.series,preset['mw'])
        self.assertEqual(w.gel.marker_editor.values(),[95,70,43])
        w._close_marker_editor()
        w._undo()
        self.assertEqual(w.lanes[0].kind,'sample')

    def test_reused_controls_follow_current_lane_and_history(self):
        w = self.win
        w._auto_lanes()
        combo = w.lane_table.cellWidget(0, 1)
        spans = [(l.x1, l.x2) for l in w.lanes]
        with patch.object(w, '_replay_history', wraps=w._replay_history) as replay:
            w._move_lane(0, 1)
            self.assertIs(w.lane_table.cellWidget(0, 1), combo)
            with patch.object(w, '_set_lane_kind') as change:
                combo.activated.emit(0)
                change.assert_called_once_with(w.lanes[0], 0, combo)
            w._undo()
            self.assertEqual([(l.x1, l.x2) for l in w.lanes], spans)
            w._redo()
            w._delete_lane(0)
            self.assertEqual(w.lane_table.rowCount(), len(spans) - 1)
            self.assertEqual(w.lanes[0].x1, spans[0][0])
            replay.assert_not_called()

    def test_detection_batches_rows_and_band_edit_preserves_history(self):
        w = self.win
        with patch.object(w, '_rebuild_lane_table', wraps=w._rebuild_lane_table) as rebuild, \
                patch.object(w, '_replay_history', wraps=w._replay_history) as replay:
            w._auto_lanes()
            rebuild.assert_called_once()
            w.run_analysis()
            rebuild.reset_mock()
            w._add_manual_band(w.lanes[0], 5, 11)
            rebuild.assert_not_called()
            replay.assert_not_called()
        intervals = list(w.lanes[0].manual_bands)
        self.assertTrue(intervals)
        w._undo()
        self.assertFalse(w.lanes[0].manual_bands)
        w._redo()
        self.assertEqual(w.lanes[0].manual_bands, intervals)

    def test_rebased_band_sensitivity_preserves_every_legacy_threshold(self):
        from bandwagon.models import project_band_sensitivity, band_prominence
        self.assertEqual(self.win.sp_prom.value(), 50)
        self.assertEqual(band_prominence(50), 11)
        for old in range(1, 101):
            value = project_band_sensitivity({'prominence': old})
            self.assertEqual(band_prominence(value), 101 - old)
        self.win.sp_prom.setValue(73)
        saved = self.win._capture_project_metadata()['analysis_params']
        self.assertEqual(project_band_sensitivity(saved), 73)
        self.assertEqual(saved['prominence'], 95)

    def test_marker_grid_preserves_metadata_selection_and_undo(self):
        w = self.win
        w._select_ribbon_tool('manual_lanes')
        w._auto_lanes()
        self.assertTrue(w.btn_marker_grid.isHidden())
        marker, sample = w.lanes
        marker.x1, marker.x2 = 8, 61
        marker.kind = 'marker'
        marker.marker_mw = [100, 50, 25]
        sample.x1, sample.x2 = 100, 120
        sample.name = 'Control'
        sample.manual_bands = [(4, 10)]
        w._commit_lanes()
        before = [l.to_dict() for l in w.lanes]
        self.assertFalse(w.btn_marker_grid.isHidden())
        w.sp_lane_n.setValue(15)
        with patch.object(w, 'run_analysis') as detect:
            w.btn_marker_grid.click()
            detect.assert_not_called()
        marker, sample = w.lanes
        self.assertEqual(marker.to_dict(), before[0])
        self.assertIs(w.gel.selected_lane, marker)
        self.assertGreaterEqual(sample.x2 - sample.x1 + 1, 54)
        self.assertEqual(sample.name, 'Control')
        self.assertEqual(sample.manual_bands, [(4, 10)])
        w._undo()
        self.assertEqual([l.to_dict() for l in w.lanes], before)

    def test_move_band_drag_clamps_and_preserves_other_lanes(self):
        from PyQt5.QtCore import QPoint, Qt
        from PyQt5.QtTest import QTest
        w = self.win
        w._auto_lanes()
        w._select_ribbon_tool('marker')
        w.run_analysis()
        w.show()
        self.app.processEvents()
        gel = w.gel
        lane, other = w.lanes
        before = list(lane.peak_bounds)
        other_peaks = other.peaks
        def at(y):
            return QPoint(round(gel._ix_to_wx((lane.x1+lane.x2)/2)), round(gel._iy_to_wy(y)))
        lane.quant_peak_y = int(lane.peaks[1])
        w.btn_add_band.click()
        w.btn_move_band.click()
        self.assertFalse(w.btn_add_band.isChecked())
        QTest.mousePress(gel, Qt.LeftButton, pos=at(lane.peaks[1]))
        QTest.keyClick(gel, Qt.Key_Escape)
        QTest.mouseRelease(gel, Qt.LeftButton, pos=at(120))
        self.assertEqual(lane.peak_bounds, before)
        w.btn_move_band.click()
        QTest.mousePress(gel, Qt.LeftButton, pos=at(lane.peaks[1]))
        QTest.mouseRelease(gel, Qt.LeftButton, pos=at(120))
        top, bottom = lane.peak_bounds[1]
        self.assertEqual(bottom, before[2][0]-1)
        self.assertEqual(bottom-top, before[1][1]-before[1][0])
        self.assertEqual(lane.quant_peak_y, (top+bottom)//2)
        self.assertIs(other.peaks, other_peaks)
        self.assertEqual(lane.manual_bands, [(top,bottom)])
        w._undo()
        self.assertFalse(w.lanes[0].manual_bands)
        w._redo()
        w.run_analysis()
        self.assertEqual(w.lanes[0].peak_bounds[1], (top,bottom))
        w.btn_exclude_band.click()
        QTest.mouseClick(gel, Qt.LeftButton, pos=at((top+bottom)//2))
        self.assertEqual(len(w.lanes[0].peaks), 2)

    def test_moving_manual_band_does_not_reveal_old_auto_peak(self):
        w = self.win
        w._auto_lanes()
        w.run_analysis()
        lane = w.lanes[0]
        original = int(lane.peaks[1])
        w._add_manual_band(lane, original-4, original+10)
        w._move_band(lane, 1, 12)
        self.assertEqual(len(lane.peaks), 3)
        self.assertNotIn(original, lane.peaks)
        self.assertIn(original, lane.excluded_peaks)

    def test_canvas_band_shortcuts_are_local_to_detection(self):
        from PyQt5.QtCore import QPoint, Qt
        from PyQt5.QtTest import QTest
        w = self.win
        w._auto_lanes()
        w._select_ribbon_tool('marker')
        w.run_analysis()
        w.show()
        self.app.processEvents()
        gel = w.gel
        gel.show_overlay = True

        def at(y):
            lane = w.lanes[0]
            return QPoint(round(gel._ix_to_wx((lane.x1 + lane.x2) / 2)), round(gel._iy_to_wy(y)))

        w.btn_add_band.click()
        QTest.keyClick(gel, Qt.Key_Escape)
        self.assertFalse(w.btn_add_band.isChecked())
        QTest.mousePress(gel, Qt.LeftButton, Qt.ShiftModifier, at(6))
        QTest.mouseRelease(gel, Qt.LeftButton, Qt.ShiftModifier, at(15))
        self.assertEqual(len(w.lanes[0].peaks), 4)
        QTest.mouseClick(gel, Qt.RightButton, pos=at(w.lanes[0].peaks[0]))
        self.assertEqual(len(w.lanes[0].peaks), 3)
        QTest.mouseClick(gel, Qt.LeftButton, pos=at(w.lanes[0].peaks[1]))
        self.assertTrue(gel.hasFocus())
        QTest.keyClick(gel, Qt.Key_Delete)
        self.assertEqual(len(w.lanes[0].peaks), 2)
        self.assertEqual(len(w.lanes[1].peaks), 3)
        w._select_ribbon_tool('results')
        QTest.mouseClick(gel, Qt.RightButton, pos=at(w.lanes[0].peaks[0]))
        self.assertEqual(len(w.lanes[0].peaks), 2)

    def test_marker_resize_preserves_sample_and_only_remeasures_marker(self):
        w = self.win
        w._auto_lanes()
        marker, sample = w.lanes
        marker.kind = 'marker'
        marker.marker_mw = [100, 50, 25]
        sample.manual_bands = [(5, 11)]
        sample.quant_peak_y = 8
        w._commit_lanes()
        w.run_analysis()
        marker, sample = w.lanes
        self.assertTrue(sample.mw)
        cell = w.result_table.item(0, 0)
        w.gel.selected_lane = marker
        marker.x2 -= 1
        with patch.object(Lane, 'analyze', autospec=True) as detect:
            w._on_lane_edge_changed()
            detect.assert_not_called()
        changed, kept = w.lanes
        self.assertIsNone(changed.peaks)
        self.assertEqual(changed.marker_mw, [100, 50, 25])
        self.assertIs(w.gel.selected_lane, changed)
        self.assertIs(kept.peaks, sample.peaks)
        self.assertIs(kept.peak_area, sample.peak_area)
        self.assertIs(kept.peak_volume, sample.peak_volume)
        self.assertEqual(kept.manual_bands, [(5, 11)])
        self.assertEqual(kept.quant_peak_y, 8)
        self.assertFalse(kept.mw)
        self.assertIs(w.result_table.item(0, 0), cell)
        self.assertEqual(w.result_table.rowCount(), len(kept.peaks))
        with patch.object(kept, 'analyze', wraps=kept.analyze) as detect:
            self.assertTrue(w.run_analysis())
            detect.assert_not_called()
        self.assertTrue(kept.mw)
        self.assertFalse(w._analysis_stale)

    def test_global_setting_change_overrides_partial_reanalysis(self):
        w = self.win
        w._auto_lanes()
        w.run_analysis()
        w.lanes[0].x2 -= 1
        w._on_lane_edge_changed()
        w.sp_prom.setValue(w.sp_prom.value() - 1)
        kept = w.lanes[1]
        with patch.object(kept, 'analyze', wraps=kept.analyze) as detect:
            self.assertTrue(w.run_analysis())
            detect.assert_called_once()

    def test_width_slider_previews_then_commits_without_moving_centres(self):
        self.win._auto_lanes()
        before = [(l.x1, l.x2) for l in self.win.lanes]
        self.win._preview_lane_width(50)
        after = self.win.gel.lane_width_preview
        self.assertEqual([(l.x1, l.x2) for l in self.win.lanes], before)
        self.assertNotEqual(after, before)
        self.assertEqual([a+b for a,b in after], [a+b for a,b in before])
        self.win.lane_width_slider.setValue(50)
        self.assertEqual([(l.x1, l.x2) for l in self.win.lanes], after)
        self.assertIsNone(self.win.gel.lane_width_preview)
        self.win._undo()
        self.assertEqual([(l.x1, l.x2) for l in self.win.lanes], before)

    def test_horizontal_range_limits_detection_and_restores_full_image_coordinates(self):
        self.win._select_ribbon_tool('manual_lanes')
        self.win.chk_lane_xrange.setChecked(True)
        self.win.sp_lane_left.setValue(20); self.win.sp_lane_right.setValue(139)
        with patch('bandwagon.lanes.lane_boundary_signal', return_value=np.ones(120)) as signal, \
                patch.object(self.win, '_split_lanes_by_count', return_value=[(0,59),(60,119)]), \
                patch('bandwagon.lanes.signal_lane_spans', return_value=[(5,40),(70,110)]):
            self.win._auto_lanes()
        self.assertEqual(signal.call_args.args[0].shape, (160,120))
        self.assertEqual([(lane.x1,lane.x2) for lane in self.win.lanes], [(25,60),(90,130)])
        self.assertEqual(self.win.gel.hrange, [20,139])
        self.assertEqual(self.win._capture_project_metadata()['analysis_params']['lane_xrange'], [20,139])
        self.win._select_ribbon_tool('marker')
        self.assertIsNone(self.win.gel.hrange)

    def test_invalid_horizontal_range_keeps_existing_lanes(self):
        self.win._auto_lanes()
        before = [(lane.x1,lane.x2) for lane in self.win.lanes]
        self.win.chk_lane_xrange.setChecked(True)
        self.win.sp_lane_left.setValue(100); self.win.sp_lane_right.setValue(20)
        with patch.object(self.win, '_info') as info:
            self.win._auto_lanes()
        info.assert_called_once()
        self.assertEqual([(lane.x1,lane.x2) for lane in self.win.lanes], before)

    def test_horizontal_range_resets_after_rotation_and_undo_restores_it(self):
        self.win._select_ribbon_tool('manual_lanes')
        self.win.chk_lane_xrange.setChecked(True)
        self.win.sp_lane_left.setValue(20); self.win.sp_lane_right.setValue(139)
        self.win._commit_document_state()
        self.win._rotate(90)
        self.assertIsNone(self.win._lane_xrange())
        self.win._undo()
        self.assertEqual(self.win._lane_xrange(), [20,139])

    def test_lane_sensitivity_waits_for_detection_and_is_saved_separately(self):
        self.win._auto_lanes()
        self.win.run_analysis()
        before = [(lane.x1, lane.x2) for lane in self.win.lanes]
        band_sensitivity = self.win.sp_prom.value()
        with patch.object(self.win, '_auto_lanes') as detect:
            self.win.sp_lane_sensitivity.setValue(80)
            detect.assert_not_called()
        self.assertFalse(self.win._analysis_stale)
        self.assertEqual(self.win.sp_prom.value(), band_sensitivity)
        self.assertEqual([(lane.x1, lane.x2) for lane in self.win.lanes], before)
        self.assertEqual(self.win._current_document_snapshot()['analysis_params']['lane_sensitivity'], 80)
        self.assertEqual(self.win._capture_project_metadata()['analysis_params']['lane_sensitivity'], 80)
        self.win._apply_document_snapshot({'analysis_params': {}})
        self.assertEqual(self.win.sp_lane_sensitivity.value(), 50)

    def test_lane_count_enter_refreshes_auto_lanes(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        image = np.full((160, 240), 230, dtype=np.uint8)
        for x in (20, 100, 180):
            for y in (30, 70, 110):
                image[y:y + 5, x:x + 40] = 25
        self.win._orig = Image.fromarray(image).convert("RGB")
        self.win._after_load("three_bands.png")
        self.win._select_ribbon_tool('manual_lanes')
        self.win.sp_lane_n.setValue(2)
        self.win._auto_lanes()
        self.assertEqual(len(self.win.lanes), 2)

        with patch.object(self.win, '_auto_lanes') as detect:
            self.win.sp_lane_n.setValue(3)
            self.win.sp_lane_n.clearFocus()
            self.win.sp_lane_n.editingFinished.emit()
            detect.assert_not_called()
        self.assertEqual(len(self.win.lanes), 2)

        self.win.show()
        self.app.processEvents()
        edit = self.win.sp_lane_n.lineEdit()
        self.win.sp_lane_n.setValue(2)
        edit.setFocus()
        edit.selectAll()
        QTest.keyClicks(edit, '3')
        QTest.keyClick(edit, Qt.Key_Return)
        self.app.processEvents()
        self.assertEqual(self.win.sp_lane_n.value(), 3)
        self.assertEqual(len(self.win.lanes), 3)

        edit.selectAll()
        QTest.keyClicks(edit, '2')
        QTest.keyClick(edit, Qt.Key_Enter)
        self.app.processEvents()
        self.assertEqual(self.win.sp_lane_n.value(), 2)
        self.assertEqual(len(self.win.lanes), 2)

    def test_marker_selection_does_not_override_independent_auto_widths(self):
        image = np.full((160, 160), 230, dtype=np.uint8)
        for y in (30, 70, 110):
            image[y:y + 5, 20:50] = 25
            image[y:y + 5, 95:145] = 25
        self.win._orig = Image.fromarray(image).convert("RGB")
        self.win._after_load("bands.png")
        self.win._auto_lanes()
        before = [(lane.x1, lane.x2) for lane in self.win.lanes]
        self.win.lane_table.item(1, 0).setText('Sample')
        self.win.lane_table.cellWidget(0, 1).activated[int].emit(1)
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        after = [(lane.x1, lane.x2) for lane in self.win.lanes]
        widths = [b - a + 1 for a, b in after]
        self.assertLess(widths[0], widths[1])
        self.assertGreaterEqual(widths[0], 30)
        self.assertGreaterEqual(widths[1], 50)
        self.assertEqual(after, before)
        self.assertEqual(self.win.lanes[1].name, 'Sample')
        self.assertTrue(all(lane.peaks is None for lane in self.win.lanes))
        self.win._undo()
        self.assertEqual([(lane.x1, lane.x2) for lane in self.win.lanes], before)
        self.win._redo()
        self.assertEqual([(lane.x1, lane.x2) for lane in self.win.lanes], after)

    def test_marker_selection_never_overwrites_manually_adjusted_width(self):
        signal = np.zeros(160); signal[20:50] = 1; signal[95:145] = 1
        with patch('bandwagon.lanes.lane_boundary_signal', return_value=signal):
            self.win._auto_lanes()
        self.win.lanes[0].x1 += 2
        self.win._on_lane_edge_changed()
        before = [(lane.x1, lane.x2) for lane in self.win.lanes]
        self.win.lane_table.cellWidget(0, 1).activated[int].emit(1)
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertEqual([(lane.x1, lane.x2) for lane in self.win.lanes], before)

    def test_auto_lanes_measure_marker_width_instead_of_image_margin(self):
        preset = {'name': 'Three bands', 'mw': [100, 50, 25]}
        self.win.marker_preset_combo.addItem(preset['name'], preset)
        self.win.marker_preset_combo.setCurrentIndex(self.win.marker_preset_combo.count() - 1)
        self.win._select_ribbon_tool('manual_lanes')
        self.win._auto_lanes(); self.win.run_analysis()
        self.assertGreater(self.win.lanes[0].x1, 0)
        self.assertLess(self.win.lanes[-1].x2, 159)
        self.assertEqual(self.win.lanes[0].kind, 'marker')
        self.assertTrue(self.win.lanes[1].mw)
        self.assertEqual(self.win._active_tool, 'manual_lanes')

    def test_legacy_overlapping_lanes_are_not_analyzed_twice(self):
        self.win.lanes = [Lane(0, 10, 90), Lane(1, 80, 140)]
        with patch.object(self.win, '_info') as info, patch.object(Lane, 'analyze') as analyze:
            self.assertFalse(self.win.run_analysis())
        info.assert_called_once()
        analyze.assert_not_called()

    def test_reference_layout_preserves_marker_metadata_and_undo(self):
        self.win._auto_lanes(); self.win.run_analysis()
        reference = self.win.lanes[0]
        reference.x1, reference.x2 = 5, 74
        reference.kind = 'marker'; reference.name = 'My ladder'
        reference.marker_mw = [100, 50, 25]
        self.win._commit_lanes()
        self.win.gel.selected_lane = self.win.lanes[0]
        previous = [lane.to_dict() for lane in self.win.lanes]
        self.win._lanes_from_reference()
        self.assertEqual([(lane.x1, lane.x2) for lane in self.win.lanes], [(5, 74), (75, 144)])
        self.assertEqual(self.win.lanes[0].name, 'My ladder')
        self.assertEqual(self.win.lanes[0].kind, 'marker')
        self.assertEqual(self.win.lanes[0].marker_mw, [100, 50, 25])
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[0])
        self.assertTrue(all(lane.profile is None for lane in self.win.lanes))
        after = [lane.to_dict() for lane in self.win.lanes]
        self.win._undo()
        self.assertEqual([lane.to_dict() for lane in self.win.lanes], previous)
        self.win._redo()
        self.assertEqual([lane.to_dict() for lane in self.win.lanes], after)

    def test_invalid_reference_layout_keeps_previous_lanes_and_analysis(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win.gel.selected_lane = self.win.lanes[0]
        before = [lane.to_dict() for lane in self.win.lanes]
        self.win.sp_lane_n.setValue(4)
        with patch.object(self.win, '_info') as info, patch.object(self.win, 'run_analysis') as analyze:
            self.win._lanes_from_reference()
        info.assert_called_once()
        analyze.assert_not_called()
        self.assertEqual([lane.to_dict() for lane in self.win.lanes], before)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.win = Analyzer()
        image = np.full((160, 160), 230, dtype=np.uint8)
        for x in (10, 90):
            for y in (30, 70, 110):
                image[y:y + 5, x:x + 50] = 25
        self.win._orig = Image.fromarray(image).convert("RGB")
        self.win._after_load("bands.png")
        self.win.sp_lane_n.setValue(2)
        self.win._select_ribbon_tool("lane_list")

    def tearDown(self):
        self.win._saved_snapshot = self.win._project_state_snapshot()
        self.win.close()

    def add_manual_lane(self):
        self.win._on_lane_added(10, 59)
        return self.win.lanes[0]

    def test_edit_bands_then_reanalyze(self):
        w = self.win
        w._auto_lanes()
        w._select_ribbon_tool('marker')
        w.btn_detect_bands.click()
        lane, other = w.lanes
        peaks = list(other.peaks)
        w._on_gel_band_selected(lane, 1)
        w.btn_exclude_band.click()
        self.assertEqual(w._active_tool, 'marker')
        self.assertEqual(len(w.lanes[0].peaks), 2)
        w.btn_add_band.click()
        w.gel.bandAdded.emit(w.lanes[0], 5, 11)
        w.btn_detect_bands.click()
        self.assertEqual(w.lanes[0].peak_bounds[0], (5, 11))
        self.assertEqual(len(w.lanes[0].peaks), 3)
        self.assertEqual(list(w.lanes[1].peaks), peaks)
        clone = Lane.from_dict(w.lanes[0].to_dict())
        self.assertEqual(clone.manual_bands, [(5, 11)])
        self.assertEqual(len(clone.excluded_peaks), 1)
        w._undo()
        self.assertFalse(w.lanes[0].manual_bands)
        self.assertTrue(w._analysis_stale)

    def test_spot_filter_keeps_raw_profile(self):
        image = np.full((120, 20), 220)
        image[20:23, :4] = 0
        image[65:70, :] = 50
        lane = Lane(0, 0, 19)
        lane.analyze(image, 10, 5)
        self.assertEqual(len(lane.peaks), 2)
        raw = lane.profile.copy()
        lane.analyze(image, 10, 5, suppress_spots=True)
        self.assertEqual(len(lane.peaks), 1)
        np.testing.assert_array_equal(raw, lane.profile)

    def test_pre_detection_inline_sequence(self):
        self.add_manual_lane()
        self.choose_marker()
        editor = self.win.gel.marker_editor
        self.assertFalse(editor.isWindow())
        editor.sequence.setText('100, 0, 25')
        editor.accept()
        self.assertEqual(self.win.lanes[0].marker_mw, [100, 0, 25])

    def choose_marker(self):
        self.win._select_ribbon_tool('marker')
        combo = self.win.lane_table.cellWidget(0, 1)
        combo.setCurrentIndex(1)
        combo.activated[int].emit(1)

    def test_explicit_band_analysis_after_lane_detection_keeps_tool(self):
        with patch.object(self.win, "run_analysis", wraps=self.win.run_analysis) as analyze:
            self.win._auto_lanes(); self.win.run_analysis()
            analyze.assert_called_once()
        self.assertEqual(len(self.win.lanes), 2)
        self.assertTrue(all(len(lane.peaks) == 3 for lane in self.win.lanes))
        self.assertEqual(self.win.result_table.rowCount(), 6)
        self.assertFalse(self.win._analysis_stale)
        self.assertEqual(self.win.analysis_notice.text(), tr("analysis_ready", n=6))
        self.assertEqual(self.win.lane_table.rowCount(), 2)
        self.assertEqual(self.win.ribbon.current_stage(), 2)

    def test_marker_selection_prepares_manual_lane_before_detection(self):
        self.add_manual_lane()
        self.choose_marker()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertIsNone(self.win.lanes[0].peaks)
        self.win.run_analysis()
        lane = self.win.lanes[0]
        self.assertEqual(lane.kind, "marker")
        self.assertEqual(lane.marker_mw, [100, 50, 25])
        self.assertEqual(lane.mw, [100, 50, 25])
        self.assertEqual(self.win.result_table.rowCount(), 3)
        self.assertEqual(self.win.ribbon.current_stage(), 3)

    def test_marker_selection_keeps_stale_results_pending(self):
        self.add_manual_lane()
        self.win.run_analysis()
        self.win.sp_prom.setValue(self.win.sp_prom.value() - 1)
        self.assertTrue(self.win._analysis_stale)
        with patch.object(self.win, "run_analysis", wraps=self.win.run_analysis) as analyze:
            self.choose_marker()
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win._close_marker_editor()
            analyze.assert_not_called()
        self.assertTrue(self.win._analysis_stale)
        self.assertEqual(self.win.lanes[0].kind, "sample")

    def test_marker_cancel_keeps_original_type_and_can_reopen(self):
        self.win._auto_lanes(); self.win.run_analysis()
        with patch.object(self.win, "run_analysis", wraps=self.win.run_analysis) as analyze:
            self.choose_marker()
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win._close_marker_editor()
            self.assertEqual(self.win.lanes[0].kind, "sample")
            self.assertEqual(self.win.lane_table.cellWidget(0, 1).currentIndex(), 0)
            self.choose_marker()
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win.gel.marker_editor.fill([100, 50, 25])
            self.win.gel.marker_editor.accept()
            self.choose_marker()
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win._close_marker_editor()
            analyze.assert_not_called()
        self.assertEqual(self.win.lanes[0].kind, "marker")

    def test_no_bands_explains_settings_without_changing_type(self):
        self.win._orig = Image.new("RGB", (160, 160), "white")
        self.win._after_load("blank.png")
        self.add_manual_lane()
        with patch.object(self.win, "_info") as info:
            self.choose_marker()
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win._close_marker_editor()
            info.assert_not_called()
        self.assertEqual(self.win.lanes[0].kind, "sample")
        self.assertEqual(self.win.lane_table.cellWidget(0, 1).currentIndex(), 0)

    def test_full_workflow_opens_mw_results_after_marker_confirmation(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win._select_ribbon_tool('manual_lanes')
        self.win.btn_detect_bands.click()
        self.assertEqual(self.win._active_tool, 'manual_lanes')
        self.win.ribbon_strips[3].buttons['marker'].click()
        self.assertEqual(self.win._active_tool, 'marker')
        self.win.marker_lane_combo.setCurrentIndex(1)
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[1])
        self.win.btn_marker_setup.click()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertEqual(self.win.lanes[1].kind, 'marker')
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertTrue(all(len(lane.mw) == 3 for lane in self.win.lanes))
        self.assertNotEqual(self.win.mw_r2_label.text(), tr('mw_regression_placeholder'))
        self.win._select_ribbon_tool('marker')
        self.assertEqual(self.win.marker_lane_combo.currentIndex(), 1)

    def test_marker_setup_cancel_keeps_preview_and_kind(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win._select_ribbon_tool('marker')
        self.win.btn_marker_setup.click()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win._close_marker_editor()
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertEqual(self.win.lanes[0].kind, 'sample')

    def test_preset_can_be_chosen_before_lane_and_applies_without_dialog(self):
        presets = [{'name': 'Test ladder', 'mw': [100, 50, 25]}]
        with patch('bandwagon.lanes.load_marker_presets', return_value=presets):
            self.win._select_ribbon_tool('marker')
            self.assertFalse(self.win.btn_marker_setup.isEnabled())
            self.win.marker_preset_combo.setCurrentIndex(1)
            self.win.sp_marker_lane.setValue(2)
            self.win._auto_lanes(); self.win.run_analysis()
            self.assertEqual(self.win.marker_preset_combo.currentText(), 'Test ladder')
            self.win.marker_lane_combo.setCurrentIndex(1)
            self.win.btn_marker_setup.click()
            self.assertIsNone(getattr(self.win.gel, 'marker_editor', None))
            self.assertEqual(self.win.lanes[0].kind, 'sample')
            self.assertEqual(self.win.lanes[1].marker_mw, [100, 50, 25])
            self.assertEqual(self.win._active_tool, 'marker')
            self.assertTrue(self.win.lanes[0].mw)
            presets[0]['mw'][0] = 200
            self.assertEqual(self.win.lanes[1].marker_mw[0], 100)
            self.win._undo()
            self.assertEqual(self.win.lanes[1].kind, 'sample')
            self.win._redo()
            self.assertEqual(self.win.lanes[1].kind, 'marker')
            self.assertEqual(self.win.lanes[1].marker_mw, [100, 50, 25])

    def test_matching_preset_reanalyzes_stale_bands_and_applies_immediately(self):
        presets = [{'name': 'Test ladder', 'mw': [100, 50, 25]}]
        with patch('bandwagon.lanes.load_marker_presets', return_value=presets):
            self.win._auto_lanes(); self.win.run_analysis()
            self.win._select_ribbon_tool('marker')
            self.win.marker_preset_combo.setCurrentIndex(1)
            self.win.sp_prom.setValue(95)
            self.assertTrue(self.win._analysis_stale)
            with patch.object(self.win, 'run_analysis', wraps=self.win.run_analysis) as analyze:
                self.win.btn_detect_bands.click()
                analyze.assert_called_once()
                self.assertIsNone(getattr(self.win.gel, 'marker_editor', None))
            self.assertEqual(self.win.lanes[0].marker_mw, [100, 50, 25])
            self.assertFalse(self.win._analysis_stale)
            self.assertEqual(self.win._active_tool, 'marker')
            self.assertTrue(self.win.lanes[1].mw)

    def test_preset_mismatch_keeps_band_matching_confirmation_and_cancel(self):
        presets = [{'name': 'Short ladder', 'mw': [100, 25]}]
        with patch('bandwagon.lanes.load_marker_presets', return_value=presets):
            self.win._auto_lanes(); self.win.run_analysis()
            self.win._select_ribbon_tool('marker')
            self.win.marker_preset_combo.setCurrentIndex(1)
            self.win._resolve_prepared_marker_here()
            self.assertEqual(self.win.gel.marker_editor.values(), [100,25,0])
            self.win._close_marker_editor()
            self.assertEqual(self.win.lanes[0].kind, 'sample')
            self.assertEqual(self.win.lanes[0].marker_mw, [])
            self.assertEqual(self.win.marker_preset_combo.currentText(), 'Short ladder')

    def test_missing_reference_points_stay_in_marker_setup(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win._select_ribbon_tool('marker')
        self.win.btn_marker_setup.click()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 0, 0])
        self.win.gel.marker_editor.accept()
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertEqual(self.win.mw_r2_label.text(), tr('mw_regression_placeholder'))
        self.assertTrue(all(not lane.mw for lane in self.win.lanes))

    def test_removing_marker_and_undo_recalculate_mw(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.choose_marker()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertTrue(self.win.lanes[1].mw)
        combo = self.win.lane_table.cellWidget(0, 1)
        combo.setCurrentIndex(0); combo.activated[int].emit(0)
        self.assertTrue(all(not lane.mw for lane in self.win.lanes))
        self.assertEqual(self.win.mw_r2_label.text(), tr('mw_regression_placeholder'))
        self.win._undo()
        self.assertEqual(self.win.lanes[0].kind, 'marker')
        self.assertTrue(self.win.lanes[1].mw)
        self.win._redo()
        self.assertTrue(all(not lane.mw for lane in self.win.lanes))

    def test_unmatched_marker_band_stays_zero_not_point_one(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.choose_marker()
        editor = self.win.gel.marker_editor
        editor.fill([100, 0, 25])
        self.assertEqual(editor.values(), [100, 0, 25])
        editor.accept()
        self.assertEqual(self.win.lanes[0].mw, [100, None, 25])

    def test_marker_dialog_only_for_marker_not_bsa(self):
        self.win._auto_lanes()
        marker_box = self.win.lane_tools['marker']
        self.assertTrue(marker_box.isHidden())
        with patch('bandwagon.lanes.QInputDialog.getDouble') as amount:
            self.win.lane_table.cellWidget(0, 1).activated[int].emit(1)
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win.gel.marker_editor.fill([100, 50, 25])
            self.win.gel.marker_editor.accept()
            self.assertTrue(marker_box.isHidden())
            self.win.lane_table.cellWidget(1, 1).activated[int].emit(2)
            self.assertTrue(marker_box.isHidden())
            amount.assert_not_called()
        self.assertEqual([lane.kind for lane in self.win.lanes], ['marker', 'bsa'])
        self.assertTrue(self.win._bsa_pending(self.win.lanes[1]))
        self.assertEqual(self.win.status.currentMessage(), tr('bsa_kind_hint'))
        self.win._select_ribbon_tool('marker')
        self.assertTrue(marker_box.isHidden())
        self.assertFalse(self.win.btn_marker_setup.isVisible())
        self.assertEqual(self.win.marker_lane_combo.currentIndex(), 0)

    def test_bsa_lanes_are_entered_in_quantitation_one_after_another(self):
        self.win._auto_lanes(); self.win.run_analysis()
        with patch('bandwagon.lanes.QInputDialog.getDouble') as amount:
            for row in (0, 1):
                self.win.lane_table.cellWidget(row, 1).activated[int].emit(2)
            amount.assert_not_called()
        self.assertEqual(self.win.std_label.text(),
                         tr('quant_bsa_pending', lanes='Lane 1, Lane 2'))
        self.win._select_ribbon_tool('quant')
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[0])
        self.assertEqual(self.win.workflow_hint.text(), tr('quant_bsa_enter_hint'))
        self.win.bsa_concentration.setValue(2); self.win.bsa_load.setValue(5)
        self.win.quant_apply.click()
        self.assertEqual(self.win.lanes[0].bsa_amount, 10)
        self.assertFalse(self.win._bsa_pending(self.win.lanes[0]))
        self.assertEqual(self.win.quant_lane_combo.currentIndex(), 1)
        self.assertIs(self.win.gel.selected_lane, self.win.lanes[1])
        self.win.bsa_concentration.setValue(2); self.win.bsa_load.setValue(10)
        self.win.quant_apply.click()
        self.assertFalse(any(self.win._bsa_pending(lane) for lane in self.win.lanes))
        self.assertEqual(self.win.quant_lane_combo.currentIndex(), 1)
        self.assertNotEqual(self.win.workflow_hint.text(), tr('quant_bsa_enter_hint'))

    def test_legacy_bsa_amount_without_concentration_is_not_pending(self):
        self.win._auto_lanes()
        lane = self.win.lanes[0]
        lane.kind = 'bsa'; lane.bsa_amount = 10
        self.assertFalse(self.win._bsa_pending(lane))
        lane.bsa_amount = 0
        self.assertTrue(self.win._bsa_pending(lane))
        lane.bsa_concentration, lane.bsa_load = 0., 5.
        self.assertFalse(self.win._bsa_pending(lane))


if __name__ == "__main__":
    unittest.main()
