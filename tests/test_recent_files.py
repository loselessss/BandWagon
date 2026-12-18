import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PIL import Image
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication

from bandwagon.app import Analyzer
from bandwagon.export_dialog import DEFAULT_OPTIONS
from bandwagon.fileio import _load_recent_files


class RecentFilesTest(unittest.TestCase):
    def test_new_window_preserves_full_resolution(self):
        path = self.directory / 'photo.png'
        source = Image.new('RGB', (1103, 1001), (15, 29, 83))
        source.putpixel((1102,1000), (255, 41, 7))
        source.save(path)
        self.win._open_path_here_or_new_window(path)
        opened = Analyzer._open_windows[-1]
        try:
            self.assertEqual(opened._orig.tobytes(), source.tobytes())
            self.assertEqual(opened._display.tobytes(), source.tobytes())
            self.assertEqual(opened._gray_orig.tobytes(), source.convert('L').tobytes())
            self.assertEqual(opened.gel._pm.toImage().pixelColor(1102,1000).getRgb()[:3], (255,41,7))
            self.assertEqual(self.win._orig.size, (100,80))
            self.assertEqual(_load_recent_files(), [str(path)])
            snapshot = opened._project_state_snapshot()
            opened._img_hash_cache = (None,None)
            self.assertEqual(snapshot, opened._project_state_snapshot())
        finally:
            opened.close()

    def test_temp_paths_filtered_from_history_and_home(self):
        import json
        temp = self.directory / 'Temp'
        temp.mkdir()
        hidden = str(temp / 'hidden.png')
        path = self.directory / 'visible.png'
        self.win._orig.save(path)
        history = self.directory / 'recent.json'
        history.write_text(json.dumps([hidden, str(path)]))
        with patch('bandwagon.fileio.tempfile.gettempdir', return_value=str(temp)), \
                patch.dict(os.environ, TEMP=str(temp), TMP=str(temp)):
            self.win._add_recent_file(hidden)
            self.assertEqual(_load_recent_files(), [str(path)])
            blank = Analyzer()
            try:
                blank.show()
                self.app.processEvents()
                self.assertEqual(list(blank.start_page.cards), [str(path)])
                blank.start_page.cards[str(path)][0].parentWidget().click()
                self.assertFalse(blank.start_page.isVisible())
                self.assertTrue(blank._main_splitter.isVisible())
            finally:
                blank.close()


    def test_home_preserves_editing_stage(self):
        self.win.show()
        self.win._select_ribbon_tool('manual_lanes')
        before = self.win._capture_workflow()
        self.win.ribbon.setCurrentIndex(0)
        self.assertTrue(self.win.start_page.isVisible())
        self.assertEqual(self.win._capture_workflow(), before)
        self.win.home_strip.buttons['resume'].click()
        self.assertTrue(self.win._main_splitter.isVisible())
        self.assertEqual(self.win._capture_workflow(), before)

    def test_failed_open_keeps_existing_window(self):
        path = self.directory / 'bad.bandwagon'
        path.write_bytes(b'invalid')
        with patch.object(self.win, '_warn') as warn, patch.object(self.win, '_target_window') as target:
            self.win._open_path_here_or_new_window(path)
            warn.assert_called_once()
            target.assert_not_called()
        self.assertFalse(self.win._opening_file)
        self.assertEqual(_load_recent_files(), [])
        self.assertEqual(self.win._orig.size, (100,80))

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd()))
        self.directory = Path(directory).resolve()
        self.enterContext(patch('bandwagon.fileio._RECENT_FILES_PATH',
                                self.directory / 'recent.json'))
        settings_path = str(self.directory / 'settings.ini')
        self.enterContext(patch('bandwagon.app.QSettings', side_effect=lambda *args:
                                QSettings(settings_path, QSettings.IniFormat)))
        self.win = Analyzer()
        self.win._orig = Image.new('RGB', (100, 80), 'white')
        self.win._after_load('clipboard.png')

    def tearDown(self):
        self.win._saved_snapshot = self.win._project_state_snapshot()
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()

    def test_save_as_records_final_extension_and_updates_menu(self):
        path = self.directory / 'new project'
        with patch('bandwagon.fileio.QFileDialog.getSaveFileName',
                   return_value=(str(path), '')):
            self.win.save_project_as()
        saved = path.with_suffix('.bandwagon')
        self.assertTrue(saved.is_file())
        self.assertEqual(_load_recent_files(), [str(saved.resolve())])
        self.win._rebuild_recent_menu()
        action = self.win.m_recent.actions()[0]
        self.assertEqual(action.text(), saved.name)
        self.assertEqual(action.toolTip(), str(saved.resolve()))

    def test_save_existing_project_moves_to_front_without_duplicates(self):
        path = str(self.directory / 'existing.bandwagon')
        self.assertTrue(self.win._write_project_file(path))
        other = str(self.directory / 'other.png')
        self.win._add_recent_file(other)
        self.win.save_project()
        self.win.save_project()
        self.assertEqual(_load_recent_files(), [path, other])

    def test_cancelled_project_save_does_not_record_file(self):
        with patch('bandwagon.fileio.QFileDialog.getSaveFileName',
                   return_value=('', '')):
            self.win.save_project_as()
        self.assertEqual(_load_recent_files(), [])

    def test_failed_project_save_keeps_recent_list(self):
        existing = str(self.directory / 'previous.png')
        self.win._add_recent_file(existing)
        target = self.directory / 'failed.bandwagon'
        with patch('bandwagon.fileio.os.replace', side_effect=OSError('disk full')), \
                patch.object(self.win, '_warn') as warning:
            self.assertFalse(self.win._write_project_file(str(target)))
        warning.assert_called_once()
        self.assertFalse(target.exists())
        self.assertEqual(_load_recent_files(), [existing])

    def test_recovery_save_does_not_record_file(self):
        path = self.directory / 'recovery.bandwagon'
        self.assertTrue(self.win._write_project_file(str(path), recovery=True))
        self.assertTrue(path.is_file())
        self.assertEqual(_load_recent_files(), [])

    def test_saved_image_is_recorded(self):
        path = self.directory / 'result.png'
        with patch.object(self.win, '_export_options', return_value=DEFAULT_OPTIONS.copy()), \
                patch('bandwagon.fileio.QFileDialog.getSaveFileName',
                      return_value=(str(path), 'PNG (*.png)')):
            self.win.save_image()
        self.assertTrue(path.is_file())
        self.assertEqual(_load_recent_files(), [str(path.resolve())])

    def test_cancelled_image_save_does_not_record_file(self):
        with patch.object(self.win, '_export_options', return_value=DEFAULT_OPTIONS.copy()), \
                patch('bandwagon.fileio.QFileDialog.getSaveFileName',
                      return_value=('', '')):
            self.win.save_image()
        self.assertEqual(_load_recent_files(), [])

    def test_failed_image_save_does_not_record_file(self):
        path = self.directory / 'result.png'
        with patch.object(self.win, '_export_options', return_value=DEFAULT_OPTIONS.copy()), \
                patch('bandwagon.fileio.QFileDialog.getSaveFileName',
                      return_value=(str(path), 'PNG (*.png)')), \
                patch('PIL.Image.Image.save', side_effect=OSError('disk full')):
            self.win.save_image()
            self.assertIn('disk full', self.win.status.currentMessage())
        self.assertEqual(_load_recent_files(), [])
