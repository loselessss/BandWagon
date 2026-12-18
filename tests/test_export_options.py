import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt5.QtCore import QSettings, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog

from bandwagon.app import Analyzer
from bandwagon.export_dialog import DEFAULT_OPTIONS, ExportDialog, render_export
from bandwagon.models import Lane


class ExportOptionsTest(unittest.TestCase):
    def test_text_size_zoom_and_save_button(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        try:
            dialog.resize(850, 640); dialog.show(); QApplication.processEvents()
            original = render_export(self.source, self.lanes, dialog.options())
            dialog.text_size.setValue(175)
            larger = render_export(self.source, self.lanes, dialog.options())
            self.assertGreater(larger.height, original.height)
            dialog.zoom.setValue(400)
            self.assertGreater(dialog.preview.minimumWidth(), dialog.preview_scroll.viewport().width())
            dialog.save_also.click()
            self.assertEqual(dialog.output, 'save')
            self.assertEqual(dialog.options()['text_size'], 175)
        finally:
            dialog.close()

    def test_save_from_copy_window_uses_same_options_for_jpeg(self):
        win = Analyzer()
        try:
            win._orig = self.source; win._after_load('original.png')
            win.lanes = self.lanes
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / 'gel.jpg'
                options = dict(DEFAULT_OPTIONS, _save_to_file=True, text_size=150)
                with patch.object(win, '_export_options', return_value=options), \
                        patch('bandwagon.fileio.QFileDialog.getSaveFileName', return_value=(str(dest), 'JPEG (*.jpg *.jpeg)')), \
                        patch('bandwagon.fileio.copy_pil_image_to_clipboard') as copied, \
                        patch.object(win, '_add_recent_file'):
                    win.copy_image()
                copied.assert_not_called()
                with Image.open(dest) as output:
                    self.assertEqual((output.format, output.mode), ('JPEG', 'RGB'))
                    self.assertEqual(output.width, self.source.width)
        finally:
            win._saved_snapshot = win._project_state_snapshot()
            win.close()
    def test_vertical_names_render_in_separate_header(self):
        options = dict(DEFAULT_OPTIONS, vertical_names=True)
        vertical = render_export(self.source, self.lanes, options)
        horizontal = render_export(self.source, self.lanes, dict(options, vertical_names=False))
        self.assertGreater(vertical.height, self.source.height)
        self.assertNotEqual(vertical.tobytes(), horizontal.tobytes())
    def test_ctrl_c_accepts_current_copy_options_but_not_save_dialog(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        dialog.show(); dialog.activateWindow(); self.app.processEvents()
        dialog.checks['bands'].setChecked(True)
        dialog.checks['bands'].setFocus(); self.app.processEvents()
        QTest.keyClick(dialog.checks['bands'], Qt.Key_C, Qt.ControlModifier)
        self.app.processEvents()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertTrue(json.loads(self.settings.value('export/options'))['bands'])
        dialog.close()
        save = ExportDialog(self.source, self.lanes, self.settings, saving=True)
        self.assertFalse(hasattr(save, 'copy_shortcut'))
        save.close()

    def test_ctrl_c_does_not_accept_empty_export(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        for check in dialog.checks.values(): check.setChecked(False)
        dialog.show(); dialog.activateWindow(); self.app.processEvents()
        QTest.keyClick(dialog, Qt.Key_C, Qt.ControlModifier)
        self.app.processEvents()
        self.assertNotEqual(dialog.result(), QDialog.Accepted)
        dialog.close()

    def test_unavailable_analysis_options_are_disabled_and_preferences_preserved(self):
        self.settings.setValue('export/options', json.dumps(dict(DEFAULT_OPTIONS, bands=True, lane_mw=True)))
        dialog = ExportDialog(self.source, self.lanes, self.settings, analysis_available=False)
        for key in ('bands', 'marker_mw', 'lane_mw'):
            self.assertFalse(dialog.checks[key].isEnabled())
            self.assertFalse(dialog.options()[key])
        for key in ('photo', 'border', 'annotation'):
            self.assertTrue(dialog.checks[key].isEnabled())
        dialog.select_all.click()
        self.assertFalse(any(dialog.options()[key] for key in ('bands', 'marker_mw', 'lane_mw')))
        dialog.accept()
        saved = json.loads(self.settings.value('export/options'))
        self.assertTrue(saved['bands']); self.assertTrue(saved['marker_mw']); self.assertTrue(saved['lane_mw'])
        dialog.close()

    def test_ctrl_c_works_when_transparency_input_has_focus(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        dialog.show(); dialog.activateWindow(); dialog.text_alpha.setFocus()
        dialog.text_alpha.lineEdit().selectAll(); self.app.processEvents()
        QTest.keyClick(dialog.text_alpha.lineEdit(), Qt.Key_C, Qt.ControlModifier)
        self.app.processEvents()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        dialog.close()

    def test_ctrl_c_in_modal_copies_once_and_reports_success(self):
        from bandwagon.app import Analyzer
        from bandwagon.i18n import tr
        win = Analyzer()
        try:
            win._orig = self.source.copy(); win._after_load('shortcut.png')
            win.show(); win.activateWindow(); self.app.processEvents()
            def press_copy():
                dialog = QApplication.activeModalWidget()
                if not isinstance(dialog, ExportDialog):
                    return
                timer.stop()
                dialog.checks['photo'].setFocus()
                QTest.keyClick(dialog.checks['photo'], Qt.Key_C, Qt.ControlModifier)
            # Isolate saved export options and never strand CI in the modal loop.
            timer = QTimer(win)
            timer.timeout.connect(press_copy)
            watchdog = QTimer(win)
            watchdog.setSingleShot(True)
            watchdog.timeout.connect(lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
            with patch.object(win, '_layout_settings', self.settings), \
                    patch('bandwagon.fileio.copy_pil_image_to_clipboard') as copy:
                timer.start(100)
                watchdog.start(5000)
                try:
                    win.copy_image()
                finally:
                    timer.stop()
                    watchdog.stop()
                copy.assert_called_once()
            self.assertEqual(win.status.currentMessage(), tr('status_copied_to_clipboard'))
        finally:
            win._saved_snapshot = win._project_state_snapshot(); win.close()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = QSettings(os.path.join(self.temp.name, "export.ini"), QSettings.IniFormat)
        self.source = Image.new("RGB", (240, 160), "white")
        self.marker = Lane(0, 20, 100)
        self.marker.kind = "marker"
        self.marker.peaks = [80]
        self.marker.mw = [50.0]
        self.sample = Lane(1, 140, 220)
        self.sample.peaks = [80]
        self.sample.mw = [30.0]
        self.lanes = [self.marker, self.sample]

    def tearDown(self):
        self.settings = None
        self.temp.cleanup()

    def test_select_all_preserves_transparency_and_persists(self):
        for saving in (False, True):
            dialog = ExportDialog(self.source, self.lanes, self.settings, saving=saving)
            for check in dialog.checks.values():
                check.setChecked(False)
            dialog.text_alpha.setValue(25)
            dialog.select_all.click()
            self.assertTrue(all(dialog.options()[key] for key in dialog.checks))
            self.assertEqual(dialog.options()['text_transparency'], 25)
            self.assertEqual(dialog.options()['graphic_transparency'], 25)
            dialog.accept()
            saved = json.loads(self.settings.value('export/options'))
            self.assertTrue(all(saved[key] for key in dialog.checks))
            dialog.close()

    def test_three_overlay_components_are_independent(self):
        empty = dict(DEFAULT_OPTIONS, photo=False, border=False, marker_mw=False, annotation=False)
        self.assertIsNone(render_export(self.source, self.lanes, empty).getchannel("A").getbbox())
        border = render_export(self.source, self.lanes, dict(empty, border=True))
        self.assertEqual(border.getpixel((20, 100))[3], 255)
        self.assertEqual(border.getpixel((60, 80))[3], 0)  # no band fills
        mw = render_export(self.source, self.lanes, dict(empty, marker_mw=True))
        self.assertIsNotNone(mw.crop((20, 0, 100, 160)).getchannel("A").getbbox())
        self.assertIsNone(mw.crop((140, 0, 220, 160)).getchannel("A").getbbox())
        names = render_export(self.source, self.lanes, dict(empty, annotation=True))
        self.assertGreater(names.height, self.source.height)
        self.assertIsNotNone(names.getchannel("A").getbbox())

    def test_text_and_graphic_transparency_are_independent(self):
        options = dict(DEFAULT_OPTIONS, photo=False, text_transparency=100, graphic_transparency=50)
        rendered = render_export(self.source, self.lanes, options)
        header = rendered.height - self.source.height
        self.assertIsNone(rendered.crop((0, 0, 240, header)).getchannel("A").getbbox())
        self.assertEqual(rendered.getpixel((20, header + 100))[3], 128)
        photo = render_export(self.source, [], dict(DEFAULT_OPTIONS, graphic_transparency=75))
        self.assertEqual(photo.size, self.source.size)
        self.assertEqual(photo.getpixel((0, 0))[3], 64)

    def test_band_ranges_follow_area_or_line_style_and_graphic_transparency(self):
        self.assertFalse(DEFAULT_OPTIONS['bands'])
        self.sample.peak_bounds = [(70, 90)]
        options = dict(DEFAULT_OPTIONS, photo=False, border=False, marker_mw=False,
                       lane_mw=False, annotation=False)
        self.assertIsNone(render_export(self.source, self.lanes, options).getchannel('A').getbbox())
        options['bands'] = True
        area = render_export(self.source, self.lanes, options, band_style='area')
        self.assertEqual(area.getpixel((180, 70))[3], 255)
        self.assertEqual(area.getpixel((180, 80))[3], 55)
        self.assertEqual(area.getpixel((180, 100))[3], 0)
        line = render_export(self.source, self.lanes, options, band_style='line')
        self.assertEqual(line.getpixel((180, 80))[3], 255)
        self.assertEqual(line.getpixel((180, 70))[3], 0)
        transparent = render_export(self.source, self.lanes,
                                    dict(options, graphic_transparency=100), band_style='area')
        self.assertIsNone(transparent.getchannel('A').getbbox())

    def test_band_option_is_remembered_and_preview_uses_current_style(self):
        old = {key: value for key, value in DEFAULT_OPTIONS.items() if key != 'bands'}
        self.settings.setValue('export/options', json.dumps(old))
        dialog = ExportDialog(self.source, self.lanes, self.settings, band_style='line')
        self.assertFalse(dialog.checks['bands'].isChecked())
        for key, check in dialog.checks.items(): check.setChecked(key == 'bands')
        dialog.refresh_preview()
        self.assertTrue(dialog.submit.isEnabled())
        self.assertEqual(dialog.band_style, 'line')
        self.assertEqual(dialog.preview.pixmap.toImage().pixelColor(180, 80).alpha(), 255)
        self.assertEqual(dialog.preview.pixmap.toImage().pixelColor(180, 70).alpha(), 0)
        dialog.accept()
        restored = ExportDialog(self.source, self.lanes, self.settings, saving=True, band_style='area')
        self.assertTrue(restored.checks['bands'].isChecked())
        self.assertEqual(restored.band_style, 'area')
        dialog.deleteLater(); restored.deleteLater()

    def test_lane_mw_is_off_by_default_and_independent_of_marker_mw(self):
        self.assertFalse(DEFAULT_OPTIONS['lane_mw'])
        empty = dict(DEFAULT_OPTIONS, photo=False, border=False, marker_mw=False, annotation=False)
        for marker, sample in ((False, True), (True, False), (True, True)):
            rendered = render_export(self.source, self.lanes,
                                     dict(empty, marker_mw=marker, lane_mw=sample))
            self.assertEqual(rendered.crop((20, 0, 100, 160)).getchannel('A').getbbox() is not None, marker)
            self.assertEqual(rendered.crop((140, 0, 220, 160)).getchannel('A').getbbox() is not None, sample)
        self.sample.kind = 'bsa'
        rendered = render_export(self.source, self.lanes, dict(empty, lane_mw=True))
        self.assertIsNotNone(rendered.crop((140, 0, 220, 160)).getchannel('A').getbbox())

    def test_old_saved_options_default_lane_mw_off_and_new_selection_is_remembered(self):
        old = {key: value for key, value in DEFAULT_OPTIONS.items() if key != 'lane_mw'}
        self.settings.setValue('export/options', json.dumps(old))
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        self.assertFalse(dialog.checks['lane_mw'].isChecked())
        dialog.checks['lane_mw'].setChecked(True)
        dialog.accept()
        restored = ExportDialog(self.source, self.lanes, self.settings, saving=True)
        self.assertTrue(restored.checks['lane_mw'].isChecked())
        restored.text_alpha.setValue(100)
        rendered = render_export(self.source, self.lanes,
                                 dict(restored.options(), photo=False, border=False, annotation=False))
        self.assertIsNone(rendered.getchannel('A').getbbox())
        dialog.deleteLater(); restored.deleteLater()

    def test_dialog_remembers_accepted_options_and_cancel_does_not_save(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        dialog.linked.setChecked(False)
        dialog.text_alpha.setValue(35)
        dialog.graphic_alpha.setValue(65)
        dialog.accept()
        saved = json.loads(self.settings.value("export/options"))
        self.assertEqual(saved["text_transparency"], 35)
        restored = ExportDialog(self.source, self.lanes, self.settings)
        self.assertEqual(restored.options(), saved)
        restored.text_alpha.setValue(80)
        restored.reject()
        self.assertEqual(json.loads(self.settings.value("export/options")), saved)
        dialog.deleteLater(); restored.deleteLater()

    def test_empty_export_is_disabled_and_linked_values_follow(self):
        dialog = ExportDialog(self.source, self.lanes, self.settings)
        dialog.text_alpha.setValue(42)
        self.assertEqual(dialog.graphic_alpha.value(), 42)
        for check in dialog.checks.values():
            check.setChecked(False)
        dialog.refresh_preview()
        self.assertFalse(dialog.submit.isEnabled())
        dialog.accept()
        self.assertIsNone(self.settings.value("export/options"))
        dialog.deleteLater()

    def test_preview_is_bounded_and_does_not_change_lanes(self):
        source = Image.new("RGB", (3600, 2400))
        dialog = ExportDialog(source, self.lanes, self.settings)
        self.assertLessEqual(max(dialog.preview_source.size), 900)
        self.assertEqual(self.marker.x1, 20)
        self.assertEqual(self.marker.peaks, [80])
        self.assertEqual(dialog.preview_lanes[0].x1, 5)
        dialog.deleteLater()

    def test_preview_text_size_and_header_match_full_export(self):
        for width, height in ((1400, 1050), (2000, 1500)):
            source = Image.new("RGB", (width, height), "white")
            n = 15
            step = width // (n + 1)
            lanes = []
            for i in range(n):
                x1 = int(step * 0.5) + i * step
                lane = Lane(i, x1, x1 + int(step * 0.65))
                lane.name = ['M', '10/14 SEC 농축', 'Control 1', 'Sample A'][i % 4]
                if i == 0:
                    lane.kind = 'marker'
                lane.peaks = [height // 4, height // 2, 3 * height // 4]
                lane.peak_bounds = [(p - 10, p + 10) for p in lane.peaks]
                lane.mw = [250.0, 75.0, 15.0]
                lanes.append(lane)
            for vertical in (False, True):
                for text_size in (50, 100, 150, 200, 250):
                    self.settings.setValue('export/options', json.dumps(dict(
                        DEFAULT_OPTIONS, photo=False, border=False, marker_mw=True,
                        lane_mw=True, annotation=True, vertical_names=vertical,
                        text_size=text_size)))
                    dialog = ExportDialog(source, lanes, self.settings)
                    try:
                        preview_qimg = dialog.preview.pixmap.toImage().convertToFormat(
                            dialog.preview.pixmap.toImage().Format_RGBA8888)
                        ptr = preview_qimg.bits()
                        ptr.setsize(preview_qimg.byteCount())
                        preview = Image.frombuffer(
                            'RGBA', (preview_qimg.width(), preview_qimg.height()),
                            bytes(ptr), 'raw', 'RGBA', 0, 1).copy()
                        full = render_export(source, lanes, dialog.options())
                        scale = dialog.preview_source.width / width
                        self.assertLessEqual(preview.width, 900)
                        full_hdr = full.height - height
                        prev_hdr = preview.height - dialog.preview_source.height
                        self.assertAlmostEqual(prev_hdr, full_hdr * scale, delta=1.5)

                        def ink_height(img, y0, y1):
                            alpha = img.crop((0, y0, img.width, y1)).getchannel('A').point(
                                lambda a: 255 if a > 40 else 0)
                            box = alpha.getbbox()
                            return 0 if box is None else box[3] - box[1]

                        full_hdr_ink = ink_height(full, 0, full_hdr)
                        prev_hdr_ink = ink_height(preview, 0, prev_hdr)
                        self.assertAlmostEqual(prev_hdr_ink, full_hdr_ink * scale, delta=2.5)
                        full_mw_ink = ink_height(full, full_hdr, full.height)
                        prev_mw_ink = ink_height(preview, prev_hdr, preview.height)
                        self.assertAlmostEqual(prev_mw_ink, full_mw_ink * scale, delta=2.5)
                    finally:
                        dialog.close()

    def test_typed_text_size_commits_on_ctrl_c(self):
        source = Image.new("RGB", (2000, 1500), "white")
        dialog = ExportDialog(source, self.lanes, self.settings)
        try:
            dialog.show(); dialog.activateWindow(); self.app.processEvents()
            edit = dialog.text_size.lineEdit()
            edit.setFocus(); edit.selectAll()
            QTest.keyClicks(edit, '185')
            QTest.keyClick(edit, Qt.Key_C, Qt.ControlModifier)
            self.app.processEvents()
            self.assertEqual(dialog.result(), QDialog.Accepted)
            self.assertEqual(dialog.options()['text_size'], 185)
            saved = json.loads(self.settings.value('export/options'))
            self.assertEqual(saved['text_size'], 185)
        finally:
            dialog.close()


if __name__ == "__main__":
    unittest.main()
