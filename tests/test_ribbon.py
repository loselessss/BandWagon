import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PIL import Image
from PyQt5.QtWidgets import QApplication, QAbstractButton
from PyQt5.QtCore import QPoint
from PyQt5.QtGui import QFont
from PyQt5.QtTest import QTest
from bandwagon.composite import CompositeStudio
from bandwagon.imaging import pil_to_pixmap
from bandwagon.ribbon import ToolStrip
from bandwagon.app import Analyzer
from bandwagon.models import Lane
from bandwagon.i18n import tr


class RibbonTest(unittest.TestCase):
    def test_western_lab_default_and_new_window(self):
        import tempfile
        from pathlib import Path
        from PyQt5.QtCore import QSettings
        with tempfile.TemporaryDirectory() as folder:
            prefs = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            with patch('bandwagon.app.QSettings', return_value=prefs):
                first = Analyzer()
                try:
                    self.assertTrue(first.ribbon_strips[0].buttons['western'].isHidden())
                    self.assertFalse(first.m_western.menuAction().isVisible())
                    first.western_lab_action.trigger()
                    second = Analyzer()
                    try:
                        self.assertTrue(second.western_lab_action.isChecked())
                        self.assertFalse(second.ribbon_strips[0].buttons['western'].isHidden())
                        second.western_lab_action.trigger()
                        self.assertTrue(first.ribbon_strips[0].buttons['western'].isHidden())
                        self.assertFalse(first.western_lab_action.isChecked())
                    finally:
                        second.close()
                finally:
                    first.close()

    def test_ribbon_and_result_tooltips_explain_actions_in_both_languages(self):
        from bandwagon import i18n
        for language in ('ko', 'en'):
            with patch.object(i18n, 'CURRENT_LANG', language):
                win = Analyzer()
                try:
                    for strip in win.ribbon_strips:
                        for key, button in strip.buttons.items():
                            with self.subTest(language=language, tool=key):
                                self.assertTrue(button.toolTip())
                                self.assertNotEqual(button.toolTip(), button.text())
                                self.assertFalse(button.toolTip().startswith('ribbon_tip_'))
                    for column in range(5):
                        header = win.result_table.horizontalHeaderItem(column)
                        self.assertTrue(header.toolTip())
                        self.assertNotEqual(header.toolTip(), header.text())
                    lane = Lane(0, 10, 50)
                    lane.name = 'Long sample name for tooltip'
                    lane.peaks = np.array([20, 50])
                    lane.peak_area = np.array([30.0, 40.0])
                    lane.peak_volume = np.array([1200.0, 1600.0])
                    lane.mw = [50.0, None]
                    win.lanes = [lane]
                    win._refresh_results()
                    for column in range(5):
                        cell = win.result_table.item(0, column)
                        self.assertIn(cell.text(), cell.toolTip())
                        self.assertIn(tr('result_cell_tip'), cell.toolTip())
                        self.assertIn(win.result_table.horizontalHeaderItem(column).toolTip(), cell.toolTip())
                    self.assertIn(tr('result_mw_missing_tip'), win.result_table.item(1, 2).toolTip())
                finally:
                    win._saved_snapshot = win._project_state_snapshot()
                    win.close()

    def test_result_columns_fit_without_horizontal_scroll(self):
        from bandwagon import i18n
        for language in ('ko', 'en'):
            with patch.object(i18n, 'CURRENT_LANG', language):
                win = Analyzer()
                try:
                    win._select_ribbon_tool('results'); win.resize(900, 620); win.show()
                    table = win.result_table
                    for points in (9, 14):
                        table.setFont(QFont(win.font().family(), points))
                        self.app.processEvents()
                        self.assertEqual(table.horizontalScrollBar().maximum(), 0)
                        self.assertEqual(table.columnCount(), 5)
                        header = table.horizontalHeader()
                        for column in range(5):
                            self.assertGreaterEqual(table.columnWidth(column),
                                header.fontMetrics().horizontalAdvance(table.horizontalHeaderItem(column).text()) + 8)
                finally:
                    win.close()

    def test_new_window_starts_on_home(self):
        win = Analyzer()
        try:
            self.assertEqual(win.ribbon.currentIndex(), 0)
            self.assertEqual(win.ribbon.tabText(0), tr('home_tab'))
            self.assertEqual(win.ribbon.tabText(1), '0  ' + tr('workflow_files'))
            self.assertFalse({'open','paste','copy'} & set(win.ribbon_strips[1].buttons))
            self.assertIs(win.quick_buttons['file'].menu(), win.m_file)
            self.assertFalse(win.workflow_next.isEnabled())
        finally:
            win.close()

    def test_detection_button_is_below_settings_and_changes_do_not_run_it(self):
        win = Analyzer()
        try:
            win._orig = Image.new('RGB', (160, 160), 'white')
            win._after_load('manual-detection.png')
            win._on_lane_added(10, 80)
            win._select_ribbon_tool('marker'); win.show(); self.app.processEvents()
            self.assertNotIn('run', win.ribbon_strips[3].buttons)
            button = win.btn_detect_bands
            self.assertTrue(button.isVisible())
            panel = button.parentWidget().parentWidget()
            self.assertGreaterEqual(button.mapTo(panel, QPoint(0, 0)).y(),
                win.band_basic_box.mapTo(panel, QPoint(0, win.band_basic_box.height())).y())
            with patch.object(win, 'run_analysis', wraps=win.run_analysis) as analyze:
                win.sp_prom.setValue(80)
                win.sp_dist.setValue(9)
                win.sl_band_thresh.setValue(50)
                self.app.processEvents()
                analyze.assert_not_called()
                button.click()
                analyze.assert_called_once()
            win._select_ribbon_tool('auto_lanes')
            self.assertFalse(button.isVisible())
            self.assertFalse(win.lane_table.isVisible())
            self.assertNotIn('auto_lanes', win.ribbon_strips[2].buttons)
            self.assertEqual(win.ribbon_strips[2].buttons['manual_lanes'].text(), tr('tool_lane_adjust'))
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_lane_type_popup_shows_all_four_rows_at_once(self):
        win = Analyzer()
        try:
            win._orig = Image.new('RGB', (200, 200), 'white')
            win._after_load('popup.png')
            win._on_lane_added(10, 50)
            win._select_ribbon_tool('lane_list')
            win.resize(900, 620); win.show(); win.activateWindow()
            combo = win.lane_table.cellWidget(0, 1)
            self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                             [tr('lane_kind_sample'), tr('lane_kind_marker'), tr('lane_kind_bsa'), tr('lane_kind_hidden')])
            for size in (9, 14):
                combo.setFont(QFont(win.font().family(), size))
                for selected in range(4):
                    combo.setCurrentIndex(selected)
                    combo.showPopup(); self.app.processEvents()
                    view = combo.view()
                    for row in range(4):
                        rect = view.visualRect(combo.model().index(row, 0))
                        self.assertTrue(view.viewport().rect().contains(rect),
                                        (size, selected, row, rect, view.viewport().rect()))
                    self.assertEqual(view.verticalScrollBar().maximum(), 0)
                    combo.hidePopup()
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_workflow_groups_analysis_and_keeps_notes_in_file_menu(self):
        win = Analyzer()
        try:
            self.assertEqual(list(win.ribbon_strips[2].buttons), ['range','manual_lanes','lane_list'])
            self.assertEqual(list(win.ribbon_strips[3].buttons), ['marker','results'])
            self.assertEqual(list(win.ribbon_strips[4].buttons), ['quant_load','quant'])
            self.assertTrue(win.ribbon.tabText(4).startswith('3-1'))
            self.assertTrue(win.ribbon.tabText(5).startswith('3-2'))
            self.assertNotIn(tr('tab_analysis'), [win.ribbon.tabText(i) for i in range(win.ribbon.count())])
            self.assertEqual(win.ribbon_tools['results'][0], 3)
            self.assertEqual(win.ribbon_tools['quant_load'][0], 4)
            self.assertEqual(win.ribbon_tools['quant'][0], 4)
            self.assertIn(win.memo_action, win.m_file.actions())
            self.assertFalse(win.memo_action.icon().isNull())
            win.memo_action.trigger()
            self.assertEqual(win.ribbon.current_stage(), 0)
            self.assertEqual(win._active_tool, 'memo')
            self.assertEqual(win.tabs.currentIndex(), 4)
            self.assertTrue(win.memo_edit.isVisibleTo(win.tabs))
            win.memo_edit.setPlainText('Keep this note')
            win.ribbon_strips[3].buttons['results'].click()
            self.assertEqual(win._active_tool, 'results')
            win.ribbon_strips[4].buttons['quant'].click()
            self.assertEqual(win._active_tool, 'quant')
            win.memo_action.trigger()
            self.assertEqual(win._active_tool, 'memo')
            self.assertEqual(win.memo_edit.toPlainText(), 'Keep this note')
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_overflow_arrows_reveal_remaining_commands(self):
        strip = ToolStrip([(str(i), 'tool_rotate', 'rotate', lambda: None, True)
                           for i in range(12)])
        try:
            strip.resize(300, 80); strip.show(); self.app.processEvents()
            bar = strip.scroll.horizontalScrollBar()
            self.assertGreater(bar.maximum(), 0)
            self.assertTrue(strip.right.isVisible())
            strip.right.click()
            self.assertGreater(bar.value(), 0)
            strip.select('11')
            self.assertTrue(strip.buttons['11'].isChecked())
            self.assertGreater(bar.value(), bar.maximum() // 2)
        finally:
            strip.close()

    def test_workflow_steps_remember_their_last_tool(self):
        win = Analyzer()
        try:
            win._select_ribbon_tool('lane_list')
            win._select_ribbon_tool('results')
            self.assertEqual(win.ribbon.current_stage(), 3)
            win.tabs.setCurrentIndex(1)
            self.assertEqual(win._active_tool, 'lane_list')
            self.assertEqual(win.tabs.currentIndex(), 1)
            win.tabs.setCurrentIndex(2)
            self.assertEqual(win._active_tool, 'results')
            win.ribbon_strips[4].buttons['quant'].click()
            self.assertEqual(win.tabs.currentIndex(), 3)
            win.ribbon.set_stage(1)
            win.ribbon.set_stage(4)
            self.assertEqual(win._active_tool, 'quant')
            self.assertEqual(win.ribbon.current_stage(), 4)
            self.assertIn(win.m_western.menuAction(), win.m_file.actions())
            self.assertIn('undo', win.quick_buttons)
        finally:
            win.close()

    def test_marker_presets_have_one_ribbon_action_and_keep_selected_tool(self):
        win = Analyzer()
        try:
            win._select_ribbon_tool('lane_list')
            button = win.marker_presets_action
            self.assertFalse(button.isCheckable())
            self.assertFalse(button.icon().isNull())
            self.assertEqual(button.toolTip(), tr('marker_preset_btn_tip'))
            self.assertEqual(sum(item.text() == tr('tool_marker_presets')
                                 for item in win.options_menu.actions()), 1)
            self.assertFalse(any(item.text() == tr('btn_manage_marker_presets')
                                 for item in win.findChildren(QAbstractButton)))
            with patch('bandwagon.lanes.load_marker_presets', return_value={}), \
                    patch('bandwagon.lanes.MarkerPresetManager') as dialog, \
                    patch('bandwagon.lanes.save_marker_presets') as save:
                dialog.return_value.exec_.return_value = 0
                button.trigger()
                dialog.assert_called_once_with({}, win)
                save.assert_not_called()
            self.assertEqual(win._active_tool, 'lane_list')
            self.assertTrue(win.ribbon_strips[2].buttons['lane_list'].isChecked())
        finally:
            win.close()

    def test_marker_presets_ribbon_saves_accepted_changes_without_image(self):
        win = Analyzer()
        try:
            presets = {'Example': [100, 50, 25]}
            with patch('bandwagon.lanes.load_marker_presets', return_value={}), \
                    patch('bandwagon.lanes.MarkerPresetManager') as dialog, \
                    patch('bandwagon.lanes.save_marker_presets') as save:
                dialog.return_value.exec_.return_value = 1
                dialog.return_value.presets = presets
                win.marker_presets_action.trigger()
                save.assert_called_once_with(presets)
            self.assertIsNone(win._orig)
            self.assertEqual(win.status.currentMessage(), tr('status_presets_saved', n=1))
        finally:
            win.close()

    def test_every_ribbon_category_and_file_command_has_an_icon(self):
        win = Analyzer()
        try:
            win.show(); self.app.processEvents()
            self.assertEqual(win.ribbon.count(), 6)
            for index in range(win.ribbon.count()):
                with self.subTest(category=win.ribbon.tabText(index)):
                    self.assertFalse(win.ribbon.tabIcon(index).isNull())
            win.ribbon.set_stage(0); self.app.processEvents()
            for name, button in win.quick_buttons.items():
                with self.subTest(command=name):
                    self.assertFalse(button.icon().isNull())
        finally:
            win.close()

    def test_lane_table_follows_tool_settings_without_large_blank_space(self):
        win = Analyzer()
        try:
            win.show()
            for size in ((1050, 850), (900, 620)):
                win.resize(*size)
                for tool in ('lane_list',):
                    with self.subTest(size=size, tool=tool):
                        win._select_ribbon_tool(tool)
                        self.app.processEvents()
                        group = win.lane_tools[tool]
                        panel = win.lane_table.parentWidget()
                        bottom = group.mapTo(panel, QPoint(0, group.height())).y()
                        self.assertLessEqual(win.lane_table.y() - bottom, 40)
                        self.assertGreater(win.lane_table.height(), 150)
        finally:
            win.close()

    def test_lane_settings_remain_compact_without_footer_actions(self):
        win = Analyzer()
        try:
            win.show()
            for size in ((1050, 850), (900, 620)):
                win.resize(*size)
                for tool in ('auto_lanes', 'range', 'manual_lanes'):
                    with self.subTest(size=size, tool=tool):
                        win._select_ribbon_tool(tool)
                        self.app.processEvents()
                        scroll = win.lane_settings_scroll
                        has_table = False
                        self.assertEqual(win.lane_table.isVisible(), has_table)
                        occupied = scroll.height() + (win.lane_table.height() if has_table else 0)
                        self.assertGreaterEqual(occupied, win.tabs.height() - 45)
        finally:
            win.close()

    def test_manual_adjustment_shows_shared_detection_settings_not_lane_list(self):
        win = Analyzer()
        try:
            win._orig = Image.new('RGB', (100, 100), 'white')
            win._after_load('manual-settings.png')
            win.lanes = [Lane(0, 10, 50)]
            win._rebuild_lane_table()
            win._select_ribbon_tool('manual_lanes'); win.show(); self.app.processEvents()
            self.assertNotIn('bands', win.ribbon_tools)
            self.assertNotIn('bands', win.ribbon_strips[2].buttons)
            self.assertFalse(win.lane_table.isVisible())
            self.assertFalse(win.btn_lane.isVisible())
            self.assertEqual(win.gel.mode, 'lane')
            self.assertFalse(win.sp_prom.isVisible())
            win._select_ribbon_tool('marker')
            for widget in (win.sp_prom, win.sp_dist, win.btn_detect_bands):
                self.assertTrue(widget.isVisible())
            self.assertFalse(win.sl_band_thresh.isVisible())
            self.assertFalse(win.combo_band_style.isVisible())
            win.band_settings_toggle.click()
            win.lane_style_toggle.click()
            for widget in (win.sl_band_thresh, win.sp_smear, win.combo_band_style):
                self.assertTrue(widget.isVisible())
            with patch.object(win, 'run_analysis', wraps=win.run_analysis) as analyze:
                win.sp_prom.setValue(80)
                analyze.assert_not_called()
                win.btn_detect_bands.click()
                analyze.assert_called_once()
            self.assertEqual(win._active_tool, 'marker')
            win._select_ribbon_tool('lane_list')
            self.assertTrue(win.lane_table.isVisible())
            self.assertFalse(win.sp_prom.isVisible())
            self.assertFalse(win.btn_detect_bands.isVisible())
            win._select_ribbon_tool('marker')
            self.assertTrue(win.sp_prom.isVisible())
            self.assertEqual(win.sp_prom.value(), 80)
            self.assertFalse(win.lane_table.isVisible())
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_detection_action_exists_only_once_and_keeps_preview(self):
        win = Analyzer()
        try:
            image = np.full((180, 120, 3), 255, dtype=np.uint8)
            image[40:46] = 20; image[100:106] = 20
            win._orig = Image.fromarray(image); win._after_load('ribbon-analysis.png')
            win.lanes = [Lane(0, 10, 50), Lane(1, 60, 100)]
            win._rebuild_lane_table(); win._select_ribbon_tool('memo'); win.show()
            self.app.processEvents()
            actions = [button for button in win.findChildren(QAbstractButton)
                       if button.text() == tr('btn_run_analysis')]
            self.assertEqual(len(actions), 1)
            self.assertIs(actions[0], win.btn_detect_bands)
            win._select_ribbon_tool('marker')
            actions[0].click(); self.app.processEvents()
            self.assertEqual(win._active_tool, 'marker')
            self.assertEqual(win.ribbon.current_stage(), 3)
            self.assertFalse(win.result_table.isVisible())
            self.assertFalse(hasattr(win, 'btn_reference_lanes'))
            self.assertTrue(win.gel.isVisible())
            self.assertEqual(win.result_table.rowCount(), 4)
            self.assertEqual(win.analysis_notice.text(), tr('analysis_ready', n=4))
            self.assertTrue(win.analysis_notice.isHidden())
            self.assertIs(win.ribbon.cornerWidget(), win.options_button)
            self.assertFalse(hasattr(win, '_band_detection_runs'))
            self.assertEqual(win.status.currentMessage(), tr('status_analysis_done', n=4))
            self.assertEqual(actions[0].toolTip(), tr('ribbon_detect_tip'))
            original = np.array(win._orig)
            view_state = (win.gel._zoom, win.gel._pan_x, win.gel._pan_y)
            self.assertGreater(win.gel._refresh_alpha, 0)
            QTest.qWait(550)
            self.assertEqual(win.gel._refresh_alpha, 0)
            actions[0].click(); self.app.processEvents()
            self.assertGreater(win.gel._refresh_alpha, 0)
            np.testing.assert_array_equal(np.array(win._orig), original)
            self.assertEqual((win.gel._zoom, win.gel._pan_x, win.gel._pan_y), view_state)
            win._select_ribbon_tool('results')
            self.assertTrue(win.analysis_notice.isHidden())
            win.sp_prom.setValue(80)
            self.assertEqual(win.analysis_notice.text(), tr('analysis_stale'))
            self.assertFalse(win.analysis_notice.isHidden())
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_analysis_without_input_does_not_switch_to_results(self):
        win = Analyzer()
        try:
            win._select_ribbon_tool('memo')
            with patch.object(win, '_info') as info:
                win.btn_detect_bands.click()
            info.assert_called_once()
            self.assertEqual(win._active_tool, 'memo')
            win._orig = Image.new('RGB', (100, 100), 'white')
            win._after_load('empty.png')
            win._select_ribbon_tool('memo')
            with patch.object(win, '_info') as info:
                win.btn_detect_bands.click()
            info.assert_called_once()
            self.assertEqual(win._active_tool, 'memo')
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_zero_detected_bands_keeps_current_tool(self):
        win = Analyzer()
        try:
            win._orig = Image.new('RGB', (100, 100), 'white'); win._after_load('empty-bands.png')
            win.lanes = [Lane(0, 10, 50)]; win._rebuild_lane_table()
            win._select_ribbon_tool('memo')
            win.btn_detect_bands.click()
            self.assertEqual(win._active_tool, 'memo')
            self.assertEqual(win.result_table.rowCount(), 0)
            self.assertEqual(win.analysis_notice.text(), tr('analysis_no_bands'))
            self.assertIs(win.ribbon.cornerWidget(), win.options_button)
            self.assertEqual(win.status.currentMessage(), tr('status_analysis_done', n=0))
            win.sp_prom.setValue(80)
            self.assertEqual(win.analysis_notice.text(), tr('analysis_stale'))
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_empty_profile_is_compact_but_real_graph_retains_its_height(self):
        win = Analyzer()
        try:
            self.assertEqual(win.profile.height(), 64)
            lane = Lane(0, 10, 40)
            lane.profile = np.arange(100, dtype=float)
            win.profile.set_lanes([lane])
            self.assertEqual(win.profile.height(), 150)
            win.profile.set_lanes([])
            self.assertEqual(win.profile.height(), 64)
        finally:
            win.close()

    def test_lane_rows_fit_controls_and_larger_name_font(self):
        win = Analyzer()
        try:
            font = QFont(win.lane_table.font()); font.setPointSize(18)
            win.lane_table.setFont(font)
            win.lanes = [Lane(0, 10, 40), Lane(1, 50, 80)]
            win.lanes[0].name = 'Long lane name / 긴 레인 이름'
            win._rebuild_lane_table()
            win._select_ribbon_tool('lane_list'); win.show(); self.app.processEvents()
            for row in range(2):
                combo = win.lane_table.cellWidget(row, 1)
                self.assertGreaterEqual(combo.height(), combo.sizeHint().height())
                self.assertGreaterEqual(win.lane_table.rowHeight(row),
                                        win.lane_table.fontMetrics().height() + 12)
            self.assertEqual(win.lane_table.item(0, 0).toolTip(), win.lanes[0].name)
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()

    def test_studio_ribbon_preserves_corners_and_matches_export_blend(self):
        errors = self.enterContext(patch('sys.excepthook'))
        studio = CompositeStudio()
        try:
            studio.show(); self.app.processEvents()
            studio._visible_img = Image.new('RGB', (100, 80), (160, 170, 180))
            studio._uv_img = Image.new('RGB', (100, 80), (60, 90, 120))
            corners = [(0, 0), (99, 0), (99, 79), (0, 79)]
            studio.gel.corners = corners[:]
            for name in ('align', 'blend', 'export', 'photos'):
                studio.ribbon.buttons[name].click()
                self.app.processEvents()
                self.assertEqual(studio.gel.corners, corners)
                self.assertEqual(studio.gel.mode, 'corner' if name == 'align' else 'view')
                self.assertEqual([key for key, widgets in studio.tool_widgets.items()
                                  if any(widget.isVisibleTo(studio) for widget in widgets)], [name])
            studio._show_studio_tool('blend')
            for bright in (True, False):
                studio.bright_bands.setChecked(bright)
                for opacity in (0, 60, 100):
                    studio.opacity_slider.setValue(opacity); studio._refresh_canvas()
                    blend, gray = studio._compute_full_res()
                    self.assertEqual(studio.gel._pm.toImage(), pil_to_pixmap(blend).toImage())
                    self.assertEqual(gray.shape, (80, 100))
            errors.assert_not_called()
        finally:
            studio.close()


if __name__ == '__main__':
    unittest.main()
