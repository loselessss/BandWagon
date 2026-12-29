import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PIL import Image
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QPushButton
from bandwagon.app import Analyzer
from bandwagon.i18n import tr


class WorkflowNavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.win = Analyzer()
        pixels = np.full((160, 160), 230, dtype=np.uint8)
        for x in (10, 90):
            for y in (30, 70, 110):
                pixels[y:y + 5, x:x + 50] = 25
        self.win._orig = Image.fromarray(pixels).convert('RGB')
        self.win._after_load('workflow.png')
        self.win.sp_lane_n.setValue(2)

    def tearDown(self):
        editor = getattr(self.win, '_inline_curve', None)
        if editor is not None: editor.cancel()
        self.win._saved_snapshot = self.win._project_state_snapshot()
        self.win.close()
        self.app.processEvents()

    def test_source_launcher_only_marks_qa_windows(self):
        import run
        from bandwagon.meta import APP_VERSION, QA_VERSION
        self.assertTrue(self.win.windowTitle().endswith('v' + APP_VERSION))
        for frozen in (True, False):
            with patch.object(run.sys, 'frozen', frozen, create=True), \
                    patch('bandwagon.__main__.main') as main:
                run._run()
                main.assert_called_once_with(qa=not frozen)
        import importlib.machinery, importlib.util
        from pathlib import Path
        loader = importlib.machinery.SourceFileLoader('run_pyw', str(Path(__file__).resolve().parents[1] / 'run.pyw'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        run_pyw = importlib.util.module_from_spec(spec)
        loader.exec_module(run_pyw)
        for frozen in (True, False):
            with patch.object(run_pyw.sys, 'frozen', frozen, create=True), \
                    patch('bandwagon.__main__.main') as main:
                run_pyw._run()
                main.assert_called_once_with(qa=not frozen)
        previous = self.app.property('bandwagonQA')
        self.app.setProperty('bandwagonQA', True)
        self.addCleanup(self.app.setProperty, 'bandwagonQA', previous)
        window = Analyzer()
        try:
            label = f'v{QA_VERSION} (QA용)'
            self.assertTrue(window.windowTitle().endswith(label))
            window._orig = Image.new('RGB', (100, 100))
            window._after_load('qa.png')
            window._refresh_title()
            self.assertTrue(window.windowTitle().endswith(label))
        finally:
            window._saved_snapshot = window._project_state_snapshot()
            window.close()

    def choose_pending(self, label):
        clicked = []
        case = self
        class ChoiceBox:
            def __init__(self): self.buttons = []; self.clicked = None
            def addButton(self, text, role):
                button = QPushButton(text)
                button.clicked.connect(lambda: setattr(self, 'clicked', button))
                self.buttons.append(button)
                return button
            def setStandardButtons(self, buttons): pass
            def exec_(self):
                for button in self.buttons:
                    if button.text() == tr(label):
                        clicked.append(label); button.click(); return 0
                case.fail('Pending-edit choice was not offered')
            def clickedButton(self): return self.clicked
        # Native QMessageBoxes are unsupported by Qt's Windows offscreen plugin;
        # keep real button clicks and test the decision handling independently.
        self.enterContext(patch.object(self.win, '_box', return_value=ChoiceBox()))
        return clicked

    def test_result_lane_roundtrip_requires_explicit_detection_after_edit(self):
        w = self.win
        w._select_ribbon_tool('manual_lanes'); w._auto_lanes()
        self.assertTrue(w.run_analysis())
        w._select_ribbon_tool('results')
        w.result_table.setCurrentCell(w.result_table.rowCount() - 1, 0)
        lane = w.gel.selected_lane
        self.assertIs(lane, w.lanes[-1])
        w.gel.set_zoom(2); w.gel._pan_x = 9; w.gel._pan_y = 4
        with patch.object(w, 'run_analysis', wraps=w.run_analysis) as detect:
            for changed in (False, True):
                w.edit_result_lane.click()
                self.assertEqual(w._active_tool, 'manual_lanes')
                self.assertIs(w.gel.selected_lane, lane)
                if changed:
                    lane.x2 -= 2; w._on_lane_edge_changed()
                    # Undo history reconstructs Lane instances on commit.
                    lane = w.lanes[-1]
                w.workflow_next.click()
                self.assertEqual(w._active_tool, 'marker' if changed else 'results')
                self.assertIs(w.gel.selected_lane, lane)
                self.assertEqual((w.gel._zoom, w.gel._pan_x, w.gel._pan_y), (2, 9, 4))
                detect.assert_not_called()

    def test_four_steps_connect_detection_marker_results_and_copy(self):
        self.assertEqual(self.win.ribbon.current_stage(), 1)
        self.win.workflow_next.click()
        self.assertEqual(self.win.ribbon.current_stage(), 2)
        self.assertEqual(self.win._active_tool, 'range')
        self.win.workflow_next.click()
        self.assertEqual(self.win._active_tool, 'manual_lanes')
        with patch.object(self.win, 'run_analysis', wraps=self.win.run_analysis) as analyze:
            self.win._auto_lanes()
            analyze.assert_not_called()
        self.win.workflow_next.click()
        self.assertEqual(self.win._active_tool, 'lane_list')
        self.win.lane_table.item(0, 0).setText('Sample A')
        self.win.lane_table.item(1, 0).setText('Ladder')
        combo = self.win.lane_table.cellWidget(1, 1)
        combo.activated[int].emit(1)
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertTrue(all(lane.peaks is None for lane in self.win.lanes))
        self.win.workflow_next.click()
        self.assertEqual(self.win.ribbon.current_stage(), 3)
        self.assertEqual(self.win._active_tool, 'marker')
        self.win.btn_detect_bands.click()
        self.assertTrue(self.win.workflow_next.isEnabled())
        self.assertEqual(self.win.lanes[1].marker_mw, [100, 50, 25])
        self.assertEqual([lane.name for lane in self.win.lanes], ['Sample A', 'Ladder'])
        self.assertTrue(self.win.lanes[0].mw)
        self.assertFalse(self.win.btn_marker_review.isVisible())
        self.win.sp_prom.setValue(85)
        self.assertFalse(self.win.workflow_next.isEnabled())
        self.assertEqual(self.win.workflow_hint.text(), tr('workflow_redetect_here'))
        self.win.btn_detect_bands.click()
        self.assertTrue(self.win.workflow_next.isEnabled())
        self.assertEqual(self.win.ribbon.current_stage(), 3)
        self.win.workflow_next.click()
        self.assertEqual(self.win.ribbon.current_stage(), 3)
        self.assertEqual(self.win.result_table.rowCount(), 6)
        self.assertEqual(self.win.lanes[1].marker_mw, [100, 50, 25])
        with patch.object(self.win, 'copy_image') as copy:
            self.win.workflow_next.click()
            copy.assert_called_once()

    def test_marker_mismatch_can_be_resolved_in_step_three(self):
        preset = {'name': 'Four bands', 'mw': [100, 75, 50, 25]}
        self.win.marker_preset_combo.addItem(preset['name'], preset)
        self.win.marker_preset_combo.setCurrentIndex(self.win.marker_preset_combo.count() - 1)
        self.win._select_ribbon_tool('manual_lanes')
        self.win._auto_lanes(); self.win.run_analysis()
        with patch('bandwagon.lanes.load_marker_presets', return_value=[preset]):
            self.win._select_ribbon_tool('marker')
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertFalse(self.win.btn_marker_review.isHidden())
        self.assertIn('3', self.win.marker_review_notice.text())
        self.win.btn_marker_review.click()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win._close_marker_editor()
        self.assertTrue(self.win._prepared_marker_pending)
        self.win.btn_marker_review.click()
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.assertEqual(self.win._active_tool, 'marker')
        self.assertEqual(self.win.lanes[0].kind, 'marker')
        self.assertTrue(self.win.lanes[1].mw)
        self.assertFalse(self.win._prepared_marker_pending)
        self.assertTrue(self.win.btn_marker_review.isHidden())

    def test_lane_redetection_preserves_names_and_types_without_detecting_bands(self):
        self.win._select_ribbon_tool('manual_lanes')
        self.win._auto_lanes()
        self.win.lane_table.item(0, 0).setText('Control')
        self.win.lane_table.item(1, 0).setText('Standard')
        combo = self.win.lane_table.cellWidget(1, 1)
        with patch.object(self.win, 'run_analysis') as analyze:
            combo.activated[int].emit(1)
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win.gel.marker_editor.fill([100, 50, 25])
            self.win.gel.marker_editor.accept()
            self.win._auto_lanes()
            analyze.assert_not_called()
        self.assertEqual([lane.name for lane in self.win.lanes], ['Control', 'Standard'])
        self.assertEqual([lane.kind for lane in self.win.lanes], ['sample', 'marker'])
        self.assertTrue(all(lane.peaks is None for lane in self.win.lanes))

    def test_reverting_marker_type_cancels_pending_preset(self):
        self.win._select_ribbon_tool('manual_lanes'); self.win._auto_lanes()
        preset = {'name': 'Saved marker', 'mw': [100, 50, 25]}
        self.win.marker_preset_combo.addItem(preset['name'], preset)
        self.win.marker_preset_combo.setCurrentIndex(self.win.marker_preset_combo.count() - 1)
        self.win.lane_table.cellWidget(0, 1).activated[int].emit(1)
        self.assertIsNotNone(self.win.gel.marker_editor)
        self.win.gel.marker_editor.fill([100, 50, 25])
        self.win.gel.marker_editor.accept()
        self.win.lane_table.cellWidget(0, 1).activated[int].emit(0)
        self.assertFalse(self.win._prepared_marker_pending)
        self.win.run_analysis()
        self.assertEqual(self.win.lanes[0].kind, 'sample')

    def test_copy_quick_action_available_in_every_stage(self):
        # The button invokes the same export-options dialog as File > Copy.
        with patch.object(self.win, '_export_options', return_value=None) as options:
            for stage in range(4):
                self.win.ribbon.set_stage(stage)
                self.win.quick_buttons['copy'].click()
                self.assertEqual(self.win.ribbon.current_stage(), stage)
            self.assertEqual(options.call_count, 4)

    def test_files_ctrl_c_works_from_ribbon_button_focus(self):
        self.win.ribbon.set_stage(0)
        self.win.show(); self.win.activateWindow(); self.app.processEvents()
        button = self.win.ribbon_strips[0].buttons['copy']
        button.setFocus(); self.app.processEvents()
        with patch.object(self.win, 'copy_image') as copy:
            QTest.keyClick(button, Qt.Key_C, Qt.ControlModifier)
            copy.assert_called_once()
        self.assertEqual(self.win.ribbon.current_stage(), 0)

    def test_files_ribbon_copies_image_without_leaving_files(self):
        self.win.ribbon.set_stage(0)
        with patch.object(self.win, '_export_options', return_value=None) as options:
            self.win.ribbon_strips[0].buttons['copy'].click()
        options.assert_called_once()
        self.assertEqual(self.win.ribbon.current_stage(), 0)

    def test_lane_stage_ctrl_c_opens_image_options_even_with_table_focus(self):
        self.win._select_ribbon_tool('manual_lanes'); self.win._auto_lanes()
        self.win._select_ribbon_tool('lane_list')
        self.win.show(); self.win.activateWindow(); self.app.processEvents()
        table = self.win.lane_table
        table.selectRow(0); table.setFocus()
        with patch.object(self.win, '_export_options', return_value=None) as options:
            QTest.keyClick(table, Qt.Key_C, Qt.ControlModifier)
            options.assert_called_once()

    def test_result_tabs_and_hidden_lane_do_not_duplicate_results(self):
        w = self.win
        w._select_ribbon_tool('manual_lanes'); w._auto_lanes()
        self.assertTrue(w.run_analysis())
        w._select_ribbon_tool('results')
        self.assertEqual(w.result_lane_tabs.count(), 3)
        self.assertEqual(w.result_table.rowCount(), 6)
        w.result_lane_tabs.setCurrentIndex(2)
        self.assertEqual([r for r in range(6) if not w.result_table.isRowHidden(r)], [3,4,5])
        w._select_ribbon_tool('lane_list')
        w.lane_table.cellWidget(1, 1).activated[int].emit(3)
        self.assertEqual(w.lanes[1].kind, 'hidden')
        self.assertEqual(w.result_lane_tabs.count(), 2)
        self.assertEqual(w.result_table.rowCount(), 3)
        w._undo()
        self.assertEqual(w.result_lane_tabs.count(), 3)
        self.assertEqual(w.result_table.rowCount(), 6)

    def test_gel_does_not_show_inherited_tooltips(self):
        from PyQt5.QtCore import QEvent
        from PyQt5.QtGui import QHelpEvent
        self.win.gel.setToolTip('must not cover the image')
        event = QHelpEvent(QEvent.ToolTip, QPoint(20, 20), QPoint(20, 20))
        with patch('bandwagon.widgets.QToolTip.showText') as popup:
            QApplication.sendEvent(self.win.gel, event)
        popup.assert_not_called()
        self.assertTrue(event.isAccepted())

    def test_free_navigation_keeps_analysis_selection_and_settings(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win._select_ribbon_tool('manual_lanes')
        lane = self.win.lanes[1]
        self.win.gel.selected_lane = lane
        before = [item.to_dict() for item in self.win.lanes]
        self.win.band_settings_toggle.setChecked(True)
        for stage in (1, 0, 2, 3):
            self.win.ribbon.set_stage(stage)
            self.assertIs(self.win.gel.selected_lane, lane)
            if stage == 3: self.assertEqual(self.win.marker_lane_combo.currentIndex(), 1)
        self.assertTrue(self.win.band_settings_toggle.isChecked())
        self.assertEqual([item.to_dict() for item in self.win.lanes], before)
        self.assertIn(lane.name, self.win.selected_lane_summary.text())

    def test_selecting_lane_edge_without_drag_does_not_invalidate_analysis(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win._select_ribbon_tool('manual_lanes'); self.win.show(); self.app.processEvents()
        lane = self.win.lanes[0]
        point = QPoint(round(self.win.gel._ix_to_wx(lane.x2)), round(self.win.gel._rect.center().y()))
        before = self.win.result_table.rowCount()
        QTest.mouseClick(self.win.gel, Qt.LeftButton, pos=point)
        self.assertIs(self.win.gel.selected_lane, lane)
        self.assertFalse(self.win._analysis_stale)
        self.assertEqual(self.win.result_table.rowCount(), before)
        self.assertTrue(self.win.workflow_next.isEnabled())

    def test_empty_stages_are_accessible_but_cannot_advance(self):
        empty = Analyzer()
        try:
            for stage in range(4):
                empty.ribbon.set_stage(stage)
                self.assertEqual(empty.ribbon.current_stage(), stage)
                self.assertFalse(empty.workflow_next.isEnabled())
                self.assertEqual(empty.workflow_hint.text(), tr('workflow_empty_hint'))
        finally: empty.close()

    def test_cancel_step_change_keeps_unapplied_crop_and_navigation(self):
        self.win._select_ribbon_tool('crop')
        self.win.gel.crop_rect = (10, 20, 140, 150)
        self.win.gel._crop_fresh = False
        clicked = self.choose_pending('btn_cancel')
        self.win.ribbon.set_stage(2)
        self.assertTrue(clicked)
        self.assertEqual(self.win.ribbon.current_stage(), 1)
        self.assertEqual(self.win._active_tool, 'crop')
        self.assertEqual(self.win.gel.crop_rect, (10, 20, 140, 150))
        self.assertEqual(self.win._orig.size, (160, 160))
        self.assertEqual(self.win.workflow_next.text(), tr('workflow_to_lanes'))

    def test_reclicking_active_crop_or_curve_keeps_unapplied_edit(self):
        self.win._select_ribbon_tool('crop')
        rect = (10, 20, 140, 150)
        self.win.gel.crop_rect = rect; self.win.gel._crop_fresh = False
        self.win.ribbon_strips[1].buttons['crop'].click()
        self.assertEqual(self.win.gel.crop_rect, rect)
        self.win._cancel_crop()
        self.win._select_ribbon_tool('bow'); self.win._reference_bow()
        editor = self.win._inline_curve
        editor.points[2] = (80, 50)
        self.win.ribbon_strips[1].buttons['bow'].click()
        self.assertIs(self.win._inline_curve, editor)
        self.assertFalse(self.win._edit_ops)

    def test_clicking_current_stage_leaves_notes_without_losing_them(self):
        self.win.memo_action.trigger()
        self.win.memo_edit.setPlainText('Workflow notes')
        self.assertEqual(self.win._active_tool, 'memo')
        self.win.ribbon.tabBarClicked.emit(2)
        self.assertEqual(self.win._active_tool, 'rotate')
        self.win.memo_action.trigger()
        self.assertEqual(self.win.memo_edit.toPlainText(), 'Workflow notes')

    def test_apply_crop_before_step_change_is_undoable(self):
        self.win._select_ribbon_tool('crop')
        self.win.gel.crop_rect = (10, 20, 140, 150)
        self.win.gel._crop_fresh = False
        clicked = self.choose_pending('workflow_apply_continue')
        self.win.ribbon.set_stage(2)
        self.assertTrue(clicked)
        self.assertEqual(self.win.ribbon.current_stage(), 2)
        self.assertEqual(self.win._orig.size, (130, 130))
        self.win._undo()
        self.assertEqual(self.win._orig.size, (160, 160))

    def test_discard_curve_before_step_change_does_not_change_pixels(self):
        before = self.win._orig.tobytes()
        self.win._select_ribbon_tool('bow')
        self.win._reference_bow()
        self.win._inline_curve.points[2] = (80, 50)
        self.win._inline_curve.preview()
        clicked = self.choose_pending('workflow_discard_continue')
        self.win.ribbon.set_stage(2)
        self.assertTrue(clicked)
        self.assertIsNone(self.win._inline_curve)
        self.assertEqual(self.win._orig.tobytes(), before)
        self.assertFalse(self.win._edit_ops)

    def test_marker_panel_fits_long_preset_and_lane_names_at_minimum_size(self):
        self.win._auto_lanes(); self.win.run_analysis()
        self.win.lanes[0].name = 'Very long sample name ' * 8
        presets = [{'name': 'Very long manufacturer and marker preset ' * 8, 'mw': [100, 50, 25]}]
        with patch('bandwagon.lanes.load_marker_presets', return_value=presets):
            self.win._select_ribbon_tool('manual_lanes')
            self.win._set_lane_kind(self.win.lanes[0], 1, self.win.lane_table.cellWidget(0, 1))
            self.assertIsNotNone(self.win.gel.marker_editor)
            self.win.gel.marker_editor.fill([100, 50, 25])
            self.win.gel.marker_editor.accept()
            self.win._select_ribbon_tool('marker')
            self.win._update_marker_presets()
        self.win.resize(900, 620); self.win.show(); self.app.processEvents()
        scroll = self.win.lane_settings_scroll
        from PyQt5.QtWidgets import QWidget
        details = [(type(w).__name__, w.objectName(), w.width(), w.minimumWidth(),
                    w.minimumSizeHint().width(), w.sizeHint().width())
                   for w in scroll.widget().findChildren(QWidget) if w.isVisible()]
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0, repr(details))
        self.assertTrue(self.win.workflow_next.isVisible())
        for combo in (self.win.marker_preset_combo, self.win.marker_lane_combo):
            self.assertFalse(combo.isVisible())
        for button in (self.win.btn_add_band, self.win.btn_exclude_band):
            self.assertTrue(button.isVisible())
            self.assertLessEqual(button.width(), scroll.viewport().width())


if __name__ == '__main__':
    unittest.main()
