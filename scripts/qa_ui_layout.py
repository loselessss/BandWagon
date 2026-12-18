"""Render representative UI states without opening desktop windows.

Run with QT_SCALE_FACTOR=1, 1.25 and 1.5 to check scaled layouts.
Screenshots are written under build/ui-qa (not tracked).
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw
from PyQt5.QtCore import QSettings, Qt, QPoint
from PyQt5.QtGui import QFontDatabase, QFont
from PyQt5.QtWidgets import QApplication
from bandwagon.app import Analyzer
from bandwagon.export_dialog import ExportDialog
from bandwagon.models import Lane
from bandwagon.dialogs import MarkerPresetManager
from bandwagon.composite import CompositeStudio
from bandwagon.update_dialog import UpdateDialog
from types import SimpleNamespace


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication([])
    # Qt's offscreen Windows plugin does not discover system fonts itself.
    if not QFontDatabase().families():
        font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf"
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))
            app.setFont(QFont("Malgun Gothic", 9))
    output = Path("build/ui-qa")
    output.mkdir(parents=True, exist_ok=True)
    scale = os.environ.get("QT_SCALE_FACTOR", "1")
    with tempfile.TemporaryDirectory() as settings_dir:
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, settings_dir)
        win = Analyzer()
        source = Image.new("RGB", (720, 520), "#c1d1dc")
        draw = ImageDraw.Draw(source)
        win._orig = source
        for x in range(80, 680, 120):
            for y in (90, 170, 280, 400):
                draw.rectangle((x, y, x + 60, y + 9), fill="#374f79")
        win._after_load("UI sample.png")
        win.lanes = [Lane(i, 70 + i * 120, 150 + i * 120) for i in range(5)]
        for lane in win.lanes:
            lane.peaks = [95, 175, 285, 405]
            lane.peak_bounds = [(y - 5, y + 5) for y in lane.peaks]
            lane.peak_area = [120.5, 234.5, 456.7, 890.1]
            lane.peak_volume = [10000, 20000, 30000, 40000]
        win.lanes[0].kind = "marker"
        win.lanes[0].mw = [100, 75, 50, 25]
        win._rebuild_lane_table(); win._refresh_results(); win.gel.set_lanes(win.lanes)
        win.resize(1000, 700); win.show()
        for index, name in ((0, "adjust"), (1, "lanes"), (2, "analysis"), (3, "quant"), (4, "memo")):
            win.tabs.setCurrentIndex(index); app.processEvents()
            win.grab().save(str(output / f"{name}-{scale}.png"))
        win.resize(900, 620); app.processEvents()
        win.grab().save(str(output / f"narrow-{scale}.png"))
        for tool, name in (("rotate", "geometry"), ("curve", "color"),
                           ("flip", "flip"), ("crop", "crop"),
                           ("bow", "bow"), ("shear", "shear"), ("brightness", "brightness"),
                           ("manual_lanes", "manual-lanes"), ("lane_list", "lane-list"),
                           ("marker", "marker-setup"), ("range", "range")):
            win._select_ribbon_tool(tool); app.processEvents()
            win.grab().save(str(output / f"{name}-{scale}.png"))
        win._select_ribbon_tool('crop')
        win.gel.crop_rect = (60, 45, 660, 480)
        win.gel._crop_fresh = False
        win.gel.cropChanged.emit(win.gel.crop_rect)
        win.gel.update(); app.processEvents()
        win.grab().save(str(output / f'crop-handles-{scale}.png'))
        win._cancel_crop()
        win._select_ribbon_tool('manual_lanes')
        win._on_gel_lane_selected(win.lanes[2])
        win.resize(1200, 800); win.gel.update(); app.processEvents()
        win.grab().save(str(output / f'calm-selected-{scale}.png'))
        selected = win.gel.selected_lane
        win.gel.set_mode('lane'); win.gel.update(); app.processEvents()
        win.grab().save(str(output / f'lane-edit-selected-{scale}.png'))
        win.gel._lane_edge_drag = (selected, 'x2')
        win.gel.update(); app.processEvents()
        win.grab().save(str(output / f'lane-edit-dragging-{scale}.png'))
        win.gel.set_mode('view'); win.gel.selected_lane = selected
        win.band_settings_toggle.setChecked(True)
        win.lane_style_toggle.setChecked(True)
        win.profile_toggle.setChecked(True)
        app.processEvents()
        win.grab().save(str(output / f'calm-expanded-{scale}.png'))
        win.resize(900, 620); app.processEvents()
        win.grab().save(str(output / f'calm-expanded-narrow-{scale}.png'))
        win._select_ribbon_tool('quant'); app.processEvents()
        win.grab().save(str(output / f'quant-setup-narrow-{scale}.png'))
        scroll = win.tabs.currentWidget()
        assert scroll.horizontalScrollBar().maximum() == 0, 'Quant controls overflow horizontally'
        assert win.workflow_next.isVisible(), 'Quant return action is inaccessible'
        win._select_ribbon_tool('rotate'); app.processEvents()
        western = win.ribbon_strips[0].buttons['western']
        western.menu().popup(western.mapToGlobal(QPoint(0, western.height())))
        app.processEvents(); western.menu().grab().save(str(output / f'western-entry-{scale}.png'))
        western.menu().hide()
        win.options_menu.popup(win.options_button.mapToGlobal(QPoint(0, win.options_button.height())))
        app.processEvents(); win.options_menu.grab().save(str(output / f'options-{scale}.png'))
        win.options_menu.hide()
        dialog = ExportDialog(source, win.lanes, win._layout_settings, win)
        dialog.checks["photo"].setChecked(False)
        dialog.refresh_preview(); dialog.show(); app.processEvents()
        dialog.grab().save(str(output / f"export-{scale}.png"))
        print(f"scale={scale}: main={win.width()}x{win.height()}, export={dialog.width()}x{dialog.height()}")
        dialog.reject()
        win._select_ribbon_tool('marker')
        win._open_marker_editor(win.lanes[0])
        app.processEvents()
        win.grab().save(str(output / f"marker-{scale}.png"))
        win._close_marker_editor()
        fixtures = [
            ('presets', MarkerPresetManager([], win)),
            ('composite', CompositeStudio(win)),
            ('update', UpdateDialog(SimpleNamespace(current_version='2.5.1', portable=False),
                SimpleNamespace(version='2.6.0', asset=None, release_notes='UI preview',
                                release_url='https://example.invalid/'), win)),
        ]
        for name, pane in fixtures:
            pane.show(); app.processEvents()
            pane.grab().save(str(output / f'{name}-{scale}.png'))
            pane.reject()
        win._select_ribbon_tool('bow')
        win._reference_bow()
        straight = win._inline_curve
        straight.points = [(0, 260), (180, 250), (330, 210), (540, 240), (719, 260)]
        straight.preview(); app.processEvents()
        win.grab().save(str(output / f"reference-curve-{scale}.png"))
        straight.cancel()
        win._select_ribbon_tool('bow')
        win.shear_slider.setValue(24); win.shear_vertical_slider.setValue(-18)
        win._commit_shear_correction()
        win.correction_tabs.widget(0).ensureWidgetVisible(win.correct_tools['shear'][1], 0, 8)
        app.processEvents()
        win.grab().save(str(output / f'parallelogram-{scale}.png'))
        win._saved_snapshot = win._project_state_snapshot()
        win.close(); app.processEvents()


if __name__ == "__main__":
    main()
