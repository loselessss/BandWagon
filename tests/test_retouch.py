import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from bandwagon.app import Analyzer
from bandwagon.retouch import bubbles, restore, checked_edits, reflections
from bandwagon.models import Lane


class RetouchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_background_tools(self):
        src = Image.new('RGB', (200, 200), 'gray')
        draw = ImageDraw.Draw(src)
        draw.ellipse((60, 60, 120, 120), outline='black', width=2)
        self.assertTrue(any(abs(x-90)<6 and abs(y-90)<6 for x,y,r in bubbles(src)))
        draw.rectangle((0,0,3,199), fill='black')
        self.assertGreater(restore(src, [{'mode':'edge'}]).getpixel((2,30))[0], 50)
        clone = dict(mode='clone', points=[[60,90],[61,90]], radius=3, source=[30,30])
        self.assertEqual(restore(src, [clone]).getpixel((60,90)), (128,128,128))
        self.assertEqual(src.getpixel((60,90)), (0,0,0))
        gradient = Image.linear_gradient('L').convert('RGB')
        self.assertLess(np.asarray(restore(gradient, [{'mode':'light'}])).std(), np.asarray(gradient).std())
        with self.assertRaises(ValueError):
            checked_edits([dict(clone, source=[-1, 2])], src.size)

    def test_apply_all_respects_bands_and_one_undo(self):
        w = Analyzer()
        try:
            w._orig = Image.new('RGB', (200, 150), (145,)*3)
            for x in (30,90,150):
                ImageDraw.Draw(w._orig).rectangle((x-4,66,x+4,74),fill='white')
            w._after_load('test')
            w._select_ribbon_tool('repair')
            lane = Lane(0,80,100)
            lane.peak_bounds = [(60,80)]
            w.lanes = [lane]
            w._snapshot_lanes_baseline()
            panel = w.retouch
            for mode in ('bubble','glare'):
                panel.mode.setCurrentIndex(panel.mode.findData(mode))
                self.assertFalse(panel.apply_all.isEnabled())
                with patch('bandwagon.retouch.bubbles',return_value=[(x,70,8) for x in (30,90,150)]):
                    panel.scan.click()
                self.assertTrue(panel.apply_all.isEnabled())
                panel.apply_all.click()
                self.assertEqual(len(panel.edits),2)
                self.assertFalse(panel.apply_all.isEnabled())
                self.assertEqual(w._display.getpixel((90,70)), (255,)*3)
                for x in (30,150):
                    self.assertLess(w._display.getpixel((x,70))[0], 185)
                w._undo()
                self.assertEqual(panel.edits,[])
                self.assertEqual(w._orig.tobytes(),w._display.tobytes())
        finally:
            w._detach_recovery()
            w._dispose_closed_window()
            self.app.processEvents()

    def test_glare_selection_and_protection(self):
        w = Analyzer()
        try:
            w._orig = Image.new('RGB', (200, 150), (145,)*3)
            ImageDraw.Draw(w._orig).rectangle((80,50,115,100),fill='white')
            self.assertFalse(bubbles(w._orig))
            self.assertEqual(len(reflections(w._orig)), 1)
            w._after_load('test')
            w._select_ribbon_tool('repair')
            w.show()
            self.app.processEvents()
            panel = w.retouch
            panel.mode.setCurrentIndex(panel.mode.findData('glare'))
            panel.find()
            self.assertTrue(panel.glare)
            p = QPoint(round(w.gel._ix_to_wx(95)),round(w.gel._iy_to_wy(75)))
            lane = Lane(0,90,110)
            lane.peak_bounds = [(60,80)]
            w.lanes = [lane]
            QTest.mouseClick(w.gel, Qt.LeftButton, pos=p)
            self.assertFalse(panel.edits)
            w.lanes = []
            QTest.mouseClick(w.gel, Qt.LeftButton, pos=p)
            self.assertEqual(len(panel.edits), 1)
            self.assertEqual(w._display.getpixel((95,75)), (145,)*3)
            self.assertEqual(w._orig.getpixel((95,75)), (255,)*3)
            w._undo()
            self.assertEqual(w._display.tobytes(), w._orig.tobytes())
            w._redo()
            self.assertEqual(w._display.getpixel((95,75)), (145,)*3)
        finally:
            w._detach_recovery()
            w._dispose_closed_window()
            self.app.processEvents()

    def test_canvas_history_and_reload(self):
        w = Analyzer()
        try:
            w._orig = Image.new('RGB', (120,100), (150,)*3)
            w._orig.putpixel((50,50), (0,)*3)
            w._after_load('test')
            w._select_ribbon_tool('repair')
            w.show()
            self.app.processEvents()
            raw = w._gray_orig.copy()
            p = QPoint(round(w.gel._ix_to_wx(50)), round(w.gel._iy_to_wy(50)))
            QTest.mouseClick(w.gel, Qt.LeftButton, pos=p)
            self.assertEqual(len(w.retouch.edits), 1)
            result = w._display.tobytes()
            self.assertGreater(w._display.getpixel((50,50))[0], 100)
            self.assertEqual(w._orig.getpixel((50,50))[0], 0)
            np.testing.assert_array_equal(raw, w._gray_orig)
            w._undo()
            self.assertEqual(w._display.getpixel((50,50))[0], 0)
            w._redo()
            self.assertEqual(w._display.tobytes(), result)
            with tempfile.TemporaryDirectory() as folder, patch('bandwagon.fileio._save_recent_files'):
                path = str(Path(folder)/'test.bandwagon')
                self.assertTrue(w._write_project_file(path))
                self.assertTrue(w.open_project(path))
                self.assertEqual(w._display.tobytes(), result)
                np.testing.assert_array_equal(raw, w._gray_orig)
            w._rotate(90)
            self.assertFalse(w.retouch.edits)
            w._undo()
            self.assertEqual(w._display.tobytes(), result)
        finally:
            w._detach_recovery()
            w._dispose_closed_window()
            self.app.processEvents()

    def test_spinboxes_accept_digits_without_prefix_blocking_selection(self):
        w = Analyzer()
        try:
            w._orig = Image.new('RGB', (120, 100), (150,) * 3)
            w._after_load('test')
            w._select_ribbon_tool('repair')
            w.show()
            self.app.processEvents()
            panel = w.retouch
            self.assertEqual(panel.radius.prefix(), '')
            self.assertEqual(panel.radius.suffix(), '')
            self.assertEqual(panel.sensitivity.prefix(), '')
            self.assertEqual(panel.sensitivity.suffix(), '')

            panel.mode.setCurrentIndex(panel.mode.findData('heal'))
            self.assertTrue(panel.radius_row.isVisible())
            self.assertFalse(panel.sensitivity_row.isVisible())
            r_edit = panel.radius.lineEdit()
            r_edit.setSelection(0, len(r_edit.text()))
            QTest.keyClicks(r_edit, '24')
            panel.radius.interpretText()
            self.assertEqual(panel.radius.value(), 24)

            panel.mode.setCurrentIndex(panel.mode.findData('glare'))
            self.assertTrue(panel.sensitivity_row.isVisible())
            self.assertFalse(panel.radius_row.isVisible())
            s_edit = panel.sensitivity.lineEdit()
            s_edit.setSelection(0, len(s_edit.text()))
            QTest.keyClicks(s_edit, '35')
            panel.sensitivity.interpretText()
            self.assertEqual(panel.sensitivity.value(), 35)
            # Partial drag selection over pure digits should still accept typing.
            s_edit.setSelection(1, len(s_edit.text()) - 1)
            QTest.keyClicks(s_edit, '8')
            panel.sensitivity.interpretText()
            self.assertEqual(panel.sensitivity.value(), 38)
        finally:
            w._detach_recovery()
            w._dispose_closed_window()
            self.app.processEvents()
