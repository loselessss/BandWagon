"""bandwagon.lanes

LanesMixin — 레인 지정(자동검출/수동추가/이동/삭제/이름/종류/마커) +
밴드 분석 실행 + MW 보정곡선 + 표준곡선. Analyzer(LanesMixin, ...)로
섞여 들어간다.

레인 구성도 GeometryMixin이 관리하는 되돌리기 스택(_record_op/
_replay_history)에 함께 기록된다 — _commit_lanes()가 "lanes" 연산을
기록하고, _apply_lanes_snapshot()이 _replay_history()의 호출을 받아
복원을 책임진다(자세한 내용은 geometry.py의 _GEOMETRY_OPS 주석 참고)."""
import numpy as np
from dataclasses import asdict
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QScrollArea, QToolButton,
    QStyledItemDelegate, QLineEdit, QSizePolicy, QListView, QDoubleSpinBox, QSlider, QTabBar,
)
from PyQt5.QtGui import QColor
from PyQt5.QtCore import Qt, QTimer, QEvent, QSize, pyqtSignal

from .i18n import tr
from .imaging import lane_boundary_signal, suppress_lane_bubbles
from .fluent_icons import icon
from .theme import *
from .models import Lane, band_prominence
from .lane_geometry import (valid_lane_spans, regular_lane_spans, signal_lane_spans,
                            resize_lane_spans, marker_grid_spans, global_lane_partition)
from .widgets import StdCurveView, FineSlider, CleanDoubleSpinBox
from .checkbox import TickCheckBox
from .dialogs import MarkerPresetManager, _dialog_style, _no_help_button
from .marker_editor import MarkerEditor
from .presets import load_marker_presets, save_marker_presets
from .quantitation import AREA_METHODS, BASELINE_METHODS, FIT_METHODS, PeakAreaSettings

LANE_KINDS = ('sample', 'marker', 'bsa', 'hidden')

class LaneKindCombo(QComboBox):
    """Fit all lane types, including popup padding and larger fonts."""
    def __init__(self):
        super().__init__()
        self.setView(QListView())
        self.setMaxVisibleItems(4)

    def showPopup(self):
        view = self.view()
        view.ensurePolished()
        rows = sum(max(view.sizeHintForRow(i), self.fontMetrics().height() + 8)
                   for i in range(self.count()))
        view.setMinimumHeight(rows + 2 * view.frameWidth() + 8)
        # Windows styles may size the popup from the currently selected short
        # label. Reserve enough width for every type, not just that label.
        view.setMinimumWidth(max(self.width(), view.sizeHintForColumn(0) + 2 * view.frameWidth() + 12))
        super().showPopup()


class ResultTable(QTableWidget):
    """Fit all five result columns while keeping headers and numbers readable."""
    def fit_columns(self):
        if not self.columnCount(): return
        header = self.horizontalHeader()
        metrics = header.fontMetrics()
        labels = [self.horizontalHeaderItem(i).text() for i in range(self.columnCount())
                  if self.horizontalHeaderItem(i) is not None]
        minimum = max([40, metrics.horizontalAdvance('99999.9') + 14]
                      + [metrics.horizontalAdvance(label) + 14 for label in labels])
        header.setMinimumSectionSize(minimum)
        self.setMinimumWidth(minimum * self.columnCount() + 2 * self.frameWidth()
                             + self.verticalScrollBar().sizeHint().width())

    def showEvent(self, event):
        self.fit_columns()
        super().showEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange): self.fit_columns()


class LaneSettingsScroll(QScrollArea):
    """Use the visible tool's height, not a cached all-tools size hint."""
    def sizeHint(self):
        content = self.widget()
        if content is None: return super().sizeHint()
        layout = content.layout()
        width = max(100, self.viewport().width())
        height = layout.totalHeightForWidth(width)
        if height < 0: height = layout.sizeHint().height()
        return QSize(layout.sizeHint().width(), height + 2 * self.frameWidth())


class LaneNameDelegate(QStyledItemDelegate):
    advanceRequested = pyqtSignal(int)
    def setEditorData(self, editor, index):
        editor.setProperty("lane_row", index.row())
        super().setEditorData(editor, index)

    def eventFilter(self, editor, event):
        if event.type() == QEvent.KeyPress and event.key() in (
                Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab):
            row = editor.property("lane_row")
            backwards = event.key() == Qt.Key_Backtab or bool(event.modifiers() & Qt.ShiftModifier)
            self.commitData.emit(editor)
            self.closeEditor.emit(editor, QStyledItemDelegate.NoHint)
            self.advanceRequested.emit(row - 1 if backwards else row + 1)
            return True
        return super().eventFilter(editor, event)


class _PinnedScrollTab(QWidget):
    """Keeps a top header widget fixed above an independently scrolling body."""
    def __init__(self, header, body, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background:{INK2};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        header_wrap = QWidget()
        header_layout = QVBoxLayout(header_wrap)
        header_layout.setContentsMargins(10, 10, 10, 0)
        header_layout.addWidget(header)
        layout.addWidget(header_wrap)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.viewport().setStyleSheet(f"background:{INK2};")
        self.scroll.setStyleSheet(
            f"QScrollArea{{background:{INK2};border:none;}}"
            f"QScrollBar:vertical{{background:{INK1};width:10px;}}"
            f"QScrollBar::handle:vertical{{background:{INK4};border-radius:5px;min-height:24px;}}"
            f"QScrollBar::add-line,QScrollBar::sub-line{{height:0;}}"
        )
        self.scroll.setWidget(body)
        layout.addWidget(self.scroll, 1)

    def horizontalScrollBar(self):
        return self.scroll.horizontalScrollBar()

    def verticalScrollBar(self):
        return self.scroll.verticalScrollBar()

    def viewport(self):
        return self.scroll.viewport()


class LanesMixin:

    def _build_tab_lanes(self):
        page = self._new_page(); v = QVBoxLayout(page); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(8)
        container = self._new_page()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(4, 4, 4, 4)
        settings_scroll = LaneSettingsScroll()
        self.lane_settings_scroll = settings_scroll
        self.lane_panel_layout = outer
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QScrollArea.NoFrame)
        settings_scroll.setWidget(page)
        outer.addWidget(settings_scroll, 1)
        box = QWidget()
        h = QVBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)

        nrow = QHBoxLayout(); nrow.setSpacing(6)
        nlabel = QLabel(tr("chk_lane_count")); nlabel.setStyleSheet(f"color:{INKT};")
        nrow.addWidget(nlabel)
        self.sp_lane_n = QSpinBox(); self.sp_lane_n.setRange(2, 60); self.sp_lane_n.setValue(15)
        self.sp_lane_n.setStyleSheet(self._spin_css())
        self.sp_lane_n.lineEdit().returnPressed.connect(self._on_lane_count_return)
        nrow.addWidget(self.sp_lane_n)
        h.addLayout(nrow)
        self.sp_lane_n.setToolTip(tr('lane_count_hint'))
        sensitivity_row = QHBoxLayout()
        sensitivity_label = QLabel(tr('lane_sensitivity'))
        sensitivity_label.setWordWrap(True)
        sensitivity_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        sensitivity_row.addWidget(sensitivity_label, 1)
        self.sp_lane_sensitivity = QSpinBox()
        self.sp_lane_sensitivity.setRange(1, 100); self.sp_lane_sensitivity.setValue(50)
        self.sp_lane_sensitivity.setStyleSheet(self._spin_css())
        self.sp_lane_sensitivity.valueChanged.connect(self._on_document_value_changed)
        self.sp_lane_sensitivity.editingFinished.connect(self._commit_document_state)
        sensitivity_row.addWidget(self.sp_lane_sensitivity)
        h.addLayout(sensitivity_row)
        sensitivity_hint = QLabel(tr('lane_sensitivity_hint')); sensitivity_hint.setWordWrap(True)
        sensitivity_hint.setStyleSheet(f'color:{MUTE};font-size:11px;')
        h.addWidget(sensitivity_hint)
        self.chk_lane_xrange = TickCheckBox(tr('lane_xrange'))
        self.chk_lane_xrange.setStyleSheet(self._checkbox_css())
        h.addWidget(self.chk_lane_xrange)
        xrange_row = QHBoxLayout()
        self.sp_lane_left = QSpinBox(); self.sp_lane_right = QSpinBox()
        for label, spin in ((tr('lane_left'), self.sp_lane_left), (tr('lane_right'), self.sp_lane_right)):
            spin.setRange(0, 1000000000); spin.setStyleSheet(self._spin_css()); spin.setSuffix('px')
            spin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            xrange_row.addWidget(QLabel(label)); xrange_row.addWidget(spin, 1)
            spin.valueChanged.connect(self._on_lane_xrange_changed)
            spin.editingFinished.connect(self._commit_document_state)
        h.addLayout(xrange_row)
        self.chk_lane_xrange.toggled.connect(self._on_lane_xrange_changed)

        auto = QPushButton(tr("btn_auto_detect_lanes")); auto.clicked.connect(self._auto_lanes)
        auto.setStyleSheet(self._btn_css())
        h.addWidget(auto)
        self.btn_marker_grid = QPushButton(tr('marker_grid'))
        self.btn_marker_grid.setStyleSheet(self._btn_css())
        self.btn_marker_grid.clicked.connect(lambda: self._auto_lanes(use_marker=True))
        self.btn_marker_grid.hide()
        h.addWidget(self.btn_marker_grid)
        h.addWidget(QLabel(tr('lane_width_scale')))
        self.lane_width_slider = QSlider(Qt.Horizontal)
        self.lane_width_slider.setRange(50, 250)
        self.lane_width_slider.setSingleStep(10)
        self.lane_width_slider.setValue(100)
        self.lane_width_slider.setTracking(False)
        self.lane_width_slider.setEnabled(False)
        h.addWidget(self.lane_width_slider)
        self.lane_width_note = QLabel()
        self.lane_width_note.setWordWrap(True)
        self.lane_width_note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.lane_width_note)
        self._show_lane_width_note(100, 0)
        self.lane_width_slider.sliderMoved.connect(self._preview_lane_width)
        self.lane_width_slider.valueChanged.connect(self._apply_lane_width)
        self.lane_width_slider.sliderReleased.connect(self._clear_lane_width_preview)
        self.selected_lane_summary = QLabel(tr('workflow_select_lane_hint'))
        self.selected_lane_summary.setWordWrap(True)
        self.selected_lane_summary.setStyleSheet(f'color:{CYAN};padding:4px 0;')
        self.selected_lane_summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.selected_lane_summary)
        manual = QWidget()
        mh = QVBoxLayout(manual)
        mh.setContentsMargins(0, 0, 0, 0)
        self.btn_lane = QPushButton(tr("btn_manual_lane_on")); self.btn_lane.setCheckable(True); self.btn_lane.setChecked(True)
        self.btn_lane.clicked.connect(self._toggle_lane_mode); self.btn_lane.setStyleSheet(self._btn_css())
        mh.addWidget(self.btn_lane)
        self.btn_lane.setToolTip(tr('lane_manual_hint'))
        # Selecting the workflow tool now activates editing on the preview.
        self.btn_lane.hide()
        management = QGroupBox(tr('tool_lane_list')); management.setStyleSheet(self._group_css())
        lh = QVBoxLayout(management)
        clear = QPushButton(tr("btn_clear_all_lanes")); clear.clicked.connect(self._on_clear_lanes_clicked); clear.setStyleSheet(self._danger_btn_css())
        lh.addWidget(clear)
        marker_box = QGroupBox(tr('tool_marker')); marker_box.setStyleSheet(self._group_css())
        marker_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        marker_layout = QVBoxLayout(marker_box)
        marker_hint = QLabel(tr('marker_setup_hint')); marker_hint.setWordWrap(True)
        marker_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        marker_layout.addWidget(marker_hint)
        marker_layout.addWidget(QLabel(tr('preset_label')))
        self.marker_preset_combo = QComboBox(); self.marker_preset_combo.setStyleSheet(self._combo_css())
        self.marker_preset_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.marker_preset_combo.setMinimumContentsLength(12)
        self.marker_preset_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        marker_layout.addWidget(self.marker_preset_combo)
        self._update_marker_presets()
        marker_layout.addWidget(QLabel(tr('marker_lane_label')))
        self.marker_lane_combo = QComboBox(); self.marker_lane_combo.setStyleSheet(self._combo_css())
        self.marker_lane_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.marker_lane_combo.setMinimumContentsLength(12)
        self.marker_lane_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.marker_lane_combo.currentIndexChanged.connect(self._on_marker_lane_changed)
        marker_layout.addWidget(self.marker_lane_combo)
        self.marker_number_label = QLabel(tr('marker_number_label'))
        marker_layout.addWidget(self.marker_number_label)
        self.sp_marker_lane = QSpinBox(); self.sp_marker_lane.setRange(1, 60)
        self.sp_marker_lane.setStyleSheet(self._spin_css())
        self.sp_marker_lane.setToolTip(tr('marker_prepare_hint'))
        marker_layout.addWidget(self.sp_marker_lane)
        self.marker_setup_status = QLabel(); self.marker_setup_status.setWordWrap(True)
        self.marker_setup_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        marker_layout.addWidget(self.marker_setup_status)
        self.btn_marker_setup = QPushButton(tr('marker_setup_action'))
        self.btn_marker_setup.setStyleSheet(self._btn_accent_css())
        self.btn_marker_setup.clicked.connect(lambda _checked=False: self._configure_marker_lane())
        marker_layout.addWidget(self.btn_marker_setup)
        self._prepared_marker_pending = False
        self.marker_preset_combo.currentIndexChanged.connect(self._on_prepared_marker_changed)
        self.sp_marker_lane.valueChanged.connect(self._on_prepared_marker_changed)
        h.addWidget(manual)
        v.addWidget(box)
        v.addWidget(management); v.addWidget(marker_box)

        vr_box = QGroupBox(tr("group_vrange")); vr_box.setStyleSheet(self._group_css())
        vrv = QVBoxLayout(vr_box); vrv.setSpacing(5)
        vr_info = QLabel(tr("vrange_intro"))
        vr_info.setStyleSheet(f"color:{MUTE};font-size:11px;"); vr_info.setWordWrap(True)
        vrv.addWidget(vr_info)
        self.btn_vrange = QPushButton(tr("btn_vrange_mode_off")); self.btn_vrange.setCheckable(True)
        self.btn_vrange.clicked.connect(self._toggle_vrange_mode); self.btn_vrange.setStyleSheet(self._btn_css())
        vrv.addWidget(self.btn_vrange)
        vr_hint = QLabel(tr("vrange_drag_hint"))
        vr_hint.setStyleSheet(f"color:{MUTE};font-size:10px;"); vr_hint.setWordWrap(True)
        vrv.addWidget(vr_hint)
        self.vrange_label = QLabel(tr("vrange_label_full", h=0))
        self.vrange_label.setStyleSheet(f"color:{CYAN};font-size:11px;font-family:'DejaVu Sans Mono';")
        vrv.addWidget(self.vrange_label)
        vr_reset = QPushButton(tr("btn_reset_vrange")); vr_reset.clicked.connect(self._clear_vrange)
        vr_reset.setStyleSheet(self._btn_css())
        vrv.addWidget(vr_reset)
        v.addWidget(vr_box)

        self.band_basic_box = QWidget()
        self.band_basic_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        basic_form = QFormLayout(self.band_basic_box)
        basic_form.setContentsMargins(0, 4, 0, 4)
        basic_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        v.addWidget(self.band_basic_box)
        details_toggle = QToolButton()
        details_toggle.setText(tr('group_band_advanced'))
        details_toggle.setCheckable(True)
        details_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        details_toggle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        details_toggle.setArrowType(Qt.RightArrow)
        details_toggle.setStyleSheet(self._disclosure_css())
        self.band_settings_toggle = details_toggle
        v.addWidget(details_toggle)
        det_box = QWidget()
        det_box.setVisible(False)
        details_toggle.toggled.connect(det_box.setVisible)
        details_toggle.toggled.connect(
            lambda expanded: details_toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow))
        f = QFormLayout(det_box)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.sp_prom = QSpinBox()
        self.sp_prom.setRange(1, 100); self.sp_prom.setValue(50)
        self.sp_prom.setStyleSheet(self._spin_css())
        self.sp_prom.setToolTip(tr("sensitivity_tip"))
        self.sp_dist = QSpinBox(); self.sp_dist.setRange(1, 50); self.sp_dist.setValue(6); self.sp_dist.setStyleSheet(self._spin_css())
        self.sp_prom.valueChanged.connect(self._on_document_value_changed)
        self.sp_dist.valueChanged.connect(self._on_document_value_changed)
        self.sp_prom.editingFinished.connect(self._commit_document_state)
        self.sp_dist.editingFinished.connect(self._commit_document_state)
        for text, control in ((tr("label_sensitivity"), self.sp_prom),
                              (tr("label_min_band_spacing"), self.sp_dist)):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            control.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            basic_form.addRow(label, control)
        self.peak_integral_method = QComboBox()
        self.peak_integral_method.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.peak_integral_method.setMinimumContentsLength(12)
        for method in BASELINE_METHODS:
            self.peak_integral_method.addItem(tr('peak_baseline_' + method), method)
        self.peak_integral_method.currentIndexChanged.connect(self._on_document_value_changed)
        basic_form.addRow(tr('peak_integration'), self.peak_integral_method)
        self.peak_area_method = QComboBox()
        self.peak_area_method.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.peak_area_method.setMinimumContentsLength(12)
        for method in AREA_METHODS:
            self.peak_area_method.addItem(tr('peak_area_' + method), method)
        basic_form.addRow(tr('peak_area_method'), self.peak_area_method)
        self.peak_fit_box = QGroupBox(tr('peak_fit_options'))
        fit_form = QFormLayout(self.peak_fit_box); fit_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.peak_fit_form = fit_form
        self.peak_fit_spins = {}
        defaults = PeakAreaSettings()
        for key, low, high, step in (('center_shift', 0, 100, .5), ('min_width', .5, 1000, .5),
                                     ('max_width', 0, 10000, .5), ('min_r2', 0, 1, .05),
                                     ('robust_percent', 1, 100, 1), ('mix_percent', -1, 100, 1)):
            spin = CleanDoubleSpinBox()
            spin.setDecimals(3 if key == 'min_r2' else 0 if key.endswith('_percent') else 1)
            spin.setRange(low, high); spin.setSingleStep(step); spin.setValue(getattr(defaults, key))
            if key != 'min_r2': spin.setSuffix(' %' if key.endswith('_percent') else ' px')
            if key == 'max_width': spin.setSpecialValueText(tr('peak_fit_auto_width'))
            if key == 'center_shift': spin.setSpecialValueText(tr('peak_fit_fixed_center'))
            if key == 'mix_percent': spin.setSpecialValueText(tr('peak_fit_auto_mix'))
            self.peak_fit_spins[key] = spin
            fit_form.addRow(tr('peak_fit_' + key), spin)
            spin.valueChanged.connect(self._on_document_value_changed)
            spin.editingFinished.connect(self._commit_document_state)
        self.peak_fit_loss = QComboBox()
        self.peak_fit_loss.addItem(tr('peak_fit_linear'), 'linear')
        self.peak_fit_loss.addItem(tr('peak_fit_soft_l1'), 'soft_l1')
        fit_form.addRow(tr('peak_fit_loss'), self.peak_fit_loss)
        basic_form.addRow(self.peak_fit_box)
        self.peak_fit_loss.currentIndexChanged.connect(self._on_document_value_changed)
        self.peak_area_method.currentIndexChanged.connect(self._update_peak_fit_controls)
        self.peak_fit_loss.currentIndexChanged.connect(self._update_peak_fit_controls)
        self.peak_area_method.currentIndexChanged.connect(self._on_document_value_changed)
        self.peak_fit_box.hide()

        # 밴드 경계(=정량 적분 범위) 임계값 — '피크 높이의 N%까지 떨어지는
        # 지점을 경계로 본다'. find_peaks의 left/right_bases(인접 피크
        # 사이 골짜기)를 그대로 쓰면 밴드가 촘촘할 때 영역이 서로 이어져
        # 보이는데, 값을 올리면 피크에 더 가깝게 끊어 경계가 좁아진다.
        # peak_area/peak_volume의 적분 범위 자체라 정량값도 함께 바뀐다.
        thresh_row = QHBoxLayout(); thresh_row.setSpacing(6)
        self.sl_band_thresh = FineSlider(Qt.Horizontal)
        self.sl_band_thresh.setRange(5, 80); self.sl_band_thresh.setValue(40)
        self.sl_band_thresh.setStyleSheet(
            f"QSlider::groove:horizontal{{height:4px;background:{INK3};border-radius:2px;}}"
            f"QSlider::handle:horizontal{{width:14px;height:14px;margin:-6px 0;"
            f"background:{INKT};border:2px solid {CYAN};border-radius:8px;}}"
            f"QSlider::sub-page:horizontal{{background:{CYAN};border-radius:2px;}}")
        self.lbl_band_thresh = QLabel("40%")
        self.lbl_band_thresh.setStyleSheet(f"color:{CYAN};font-family:'DejaVu Sans Mono';")
        self.lbl_band_thresh.setFixedWidth(36)
        self.sl_band_thresh.valueChanged.connect(
            lambda v: self.lbl_band_thresh.setText(f"{v}%"))
        self.sl_band_thresh.valueChanged.connect(self._on_document_value_changed)
        self.sl_band_thresh.sliderReleased.connect(self._commit_document_state)
        thresh_row.addWidget(self.sl_band_thresh, 1)
        thresh_row.addWidget(self.lbl_band_thresh)
        thresh_label = QLabel(tr("label_band_threshold"))
        thresh_label.setToolTip(tr("band_threshold_tip"))
        f.addRow(thresh_label, thresh_row)

        # smear(폭 넓게 퍼진 피크) 자동 제외. 0=끔(기본값) — 0보다 크게
        # 두면, 밴드 경계 폭(위~아래 길이, px)이 이 값을 넘는 피크는
        # smear로 보아 결과(표/정량값/MW 계산)에서 통째로 뺀다. 상대적인
        # '뾰족함' 비율이 아니라 절대 길이(px) 제한이라 동작이 직관적이다.
        smear_row = QHBoxLayout(); smear_row.setSpacing(6)
        self.sl_smear = FineSlider(Qt.Horizontal)
        self.sl_smear.setRange(0, 500); self.sl_smear.setValue(0)
        self.sl_smear.setStyleSheet(
            f"QSlider::groove:horizontal{{height:4px;background:{INK3};border-radius:2px;}}"
            f"QSlider::handle:horizontal{{width:14px;height:14px;margin:-6px 0;"
            f"background:{INKT};border:2px solid {CYAN};border-radius:8px;}}"
            f"QSlider::sub-page:horizontal{{background:{CYAN};border-radius:2px;}}")
        self.sp_smear = QSpinBox(); self.sp_smear.setRange(0, 500); self.sp_smear.setValue(0)
        self.sp_smear.setSuffix("px"); self.sp_smear.setFixedWidth(70)
        self.sp_smear.setStyleSheet(self._spin_css())
        self.sl_smear.valueChanged.connect(self.sp_smear.setValue)
        self.sp_smear.valueChanged.connect(self.sl_smear.setValue)
        self.sl_smear.valueChanged.connect(self._on_document_value_changed)
        self.sl_smear.sliderReleased.connect(self._commit_document_state)
        self.sp_smear.editingFinished.connect(self._commit_document_state)
        smear_row.addWidget(self.sl_smear, 1)
        smear_row.addWidget(self.sp_smear)
        smear_label = QLabel(tr("label_smear_thresh"))
        smear_label.setToolTip(tr("smear_thresh_tip"))
        f.addRow(smear_label, smear_row)
        v.addWidget(det_box)

        # 밴드 표시 방식: 선(피크 위치 한 줄) / 영역(경계 박스). 둘 다 같은
        # peak_bounds를 쓰므로 정량값과는 무관 — 순수하게 화면/저장 이미지의
        # 표시 방법만 바꾼다.
        style_row = QHBoxLayout(); style_row.setSpacing(6)
        style_label = QLabel(tr("label_band_display"))
        style_label.setWordWrap(True)
        style_row.addWidget(style_label)
        self.combo_band_style = QComboBox()
        self.combo_band_style.addItems([tr("band_style_area"), tr("band_style_line")])
        self.combo_band_style.setStyleSheet(self._combo_css())
        self.combo_band_style.currentIndexChanged.connect(self._on_band_style_changed)
        style_row.addWidget(self.combo_band_style, 1)
        self.lane_style_toggle = QToolButton()
        self.lane_style_toggle.setText(tr('group_overlay_display'))
        self.lane_style_toggle.setCheckable(True)
        self.lane_style_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.lane_style_toggle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lane_style_toggle.setArrowType(Qt.RightArrow)
        self.lane_style_toggle.setStyleSheet(self._disclosure_css())
        v.addWidget(self.lane_style_toggle)
        style_wrap = QWidget()
        style_layout = QVBoxLayout(style_wrap)
        style_layout.setContentsMargins(0, 0, 0, 0)
        style_layout.addLayout(style_row)
        self.chk_focus_overlay = TickCheckBox(tr('focus_overlay'))
        self.chk_focus_overlay.setToolTip(tr('focus_overlay_tip'))
        self.chk_focus_overlay.setStyleSheet(self._checkbox_css())
        self.chk_focus_overlay.setChecked(self._layout_settings.value('view/focus_overlay', True, type=bool))
        self.gel.focus_overlay = self.chk_focus_overlay.isChecked()
        self.chk_focus_overlay.toggled.connect(self._set_focus_overlay)
        style_layout.addWidget(self.chk_focus_overlay)
        self.chk_vertical_lane_names = TickCheckBox(tr('vertical_lane_names'))
        self.chk_vertical_lane_names.setStyleSheet(self._checkbox_css())
        self.chk_vertical_lane_names.setChecked(self._layout_settings.value('view/vertical_lane_names', False, type=bool))
        self.gel.vertical_lane_names = self.chk_vertical_lane_names.isChecked()
        self.chk_vertical_lane_names.toggled.connect(self._set_vertical_lane_names)
        style_layout.addWidget(self.chk_vertical_lane_names)
        v.addWidget(style_wrap)
        style_wrap.hide()
        self.lane_style_toggle.toggled.connect(style_wrap.setVisible)
        self.lane_style_toggle.toggled.connect(lambda expanded:
            self.lane_style_toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow))

        self.band_detect_wrap = QWidget()
        self.band_detect_wrap.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        detect_layout = QVBoxLayout(self.band_detect_wrap); detect_layout.setContentsMargins(0, 4, 0, 0)
        self.btn_detect_bands = QPushButton(tr('btn_run_analysis'))
        self.btn_detect_bands.setIcon(icon('analysis'))
        self.btn_detect_bands.setStyleSheet(self._btn_accent_css())
        self.btn_detect_bands.setToolTip(tr('ribbon_detect_tip'))
        self.btn_detect_bands.clicked.connect(lambda _checked=False: self._run_band_detection())
        detect_layout.addWidget(self.btn_detect_bands)
        self.chk_spots = TickCheckBox(tr('spots'))
        self.chk_spots.toggled.connect(self._on_document_value_changed)
        detect_layout.addWidget(self.chk_spots)
        edits = QHBoxLayout()
        self.btn_add_band = QPushButton(tr('add_band'))
        self.btn_move_band = QPushButton(tr('move_band'))
        self.gel.bandAdded.connect(self._add_manual_band)
        self.gel.bandMoved.connect(self._move_band)
        self.gel.bandExcludeRequested.connect(self._exclude_band)
        self.gel.bandEditCancelled.connect(self._cancel_band_tool)
        self.btn_exclude_band = QPushButton(tr('exclude_band'))
        self.band_tools = {'add': self.btn_add_band, 'move': self.btn_move_band,
                           'exclude': self.btn_exclude_band}
        for mode, button in self.band_tools.items():
            button.setCheckable(True)
            button.toggled.connect(lambda checked, m=mode: self._toggle_band_tool(m, checked))
            button.setStyleSheet(self._btn_css() + 'QPushButton:checked{background:#245269;border:1px solid #68d6ff;}')
            edits.addWidget(button, 1)
        detect_layout.addLayout(edits)
        self.marker_review_notice = QLabel(); self.marker_review_notice.setWordWrap(True)
        self.marker_review_notice.setStyleSheet(f'color:{MUTE};font-size:11px;')
        self.btn_marker_review = QPushButton(tr('marker_review_here'))
        self.btn_marker_review.setStyleSheet(self._btn_css())
        self.btn_marker_review.clicked.connect(self._resolve_prepared_marker_here)
        marker_layout.addWidget(self.marker_review_notice)
        marker_layout.addWidget(self.btn_marker_review)
        self.marker_review_notice.hide(); self.btn_marker_review.hide()
        v.insertWidget(v.indexOf(self.band_basic_box) + 1, self.band_detect_wrap)
        # In step three the extraction controls must be reachable before the
        # marker mapping panel, including at the minimum window height.
        v.removeWidget(self.band_basic_box); v.removeWidget(self.band_detect_wrap)
        v.insertWidget(0, self.band_basic_box); v.insertWidget(1, self.band_detect_wrap)
        self.align_button = QPushButton(tr('align_action'))
        self.align_button.setStyleSheet(self._btn_css())
        self.align_button.clicked.connect(self._align_selected_marker)
        v.insertWidget(2, self.align_button)

        v.addStretch()

        self.lane_table = QTableWidget(0, 3)
        self.lane_table.setHorizontalHeaderLabels([tr("lane_col_name"), tr("lane_col_type"), tr("lane_col_order_delete")])
        self.lane_table.verticalHeader().setVisible(False)
        # 세 칸 다 Interactive로 둬서 사용자가 경계를 드래그해 폭 비중을
        # 직접 조절할 수 있게 한다(예전엔 이름=Stretch/유형·순서삭제=
        # ResizeToContents로 고정돼 있어 아예 손으로 조절할 수 없었다).
        # 시작 폭은 예전 자동 크기와 비슷하게 맞춰둔다.
        header = self.lane_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        self.lane_table.setColumnWidth(0, 106)
        self.lane_table.setColumnWidth(1, 82)
        self.lane_table.setColumnWidth(2, 94)
        self.lane_table.setStyleSheet(self._table_css() +
            'QTableWidget QLineEdit{padding:2px 4px;}')
        delegate = LaneNameDelegate(self.lane_table)
        delegate.advanceRequested.connect(lambda row: QTimer.singleShot(10, lambda: self._edit_next_lane_name(row)))
        self.lane_table.setItemDelegateForColumn(0, delegate)
        self.lane_table.cellChanged.connect(self._on_lane_renamed)
        self.lane_table.currentCellChanged.connect(self._on_lane_table_selected)
        self.lane_table.verticalHeader().setDefaultSectionSize(32)
        # Keep the table outside the settings scroll area to avoid nested scrolling.
        self.lane_table.setMinimumHeight(150)
        outer.addWidget(self.lane_table, 1)
        # Unused height belongs below the controls, never between settings and table.
        self.lane_panel_bottom_index = outer.count()
        outer.addStretch()
        self.tabs.addTab(container, tr("tab_lanes"))
        self.lane_tools = {'manual_lanes': box,
                           'lane_list': management, 'range': vr_box,
                           'marker': marker_box}
        self.band_settings_box = det_box
        self.lane_style_wrap = style_wrap
        self._show_lane_tool('manual_lanes')

    def _show_lane_tool(self, name):
        self._clear_lane_width_preview()
        show_detection = name == 'marker'
        self.align_button.setVisible(show_detection)
        # Keep legacy preset widgets for loading older project settings only.
        for key, widget in self.lane_tools.items():
            widget.setVisible(key == name and key != 'marker')
        self.band_basic_box.setVisible(show_detection)
        self.band_settings_box.setVisible(show_detection and self.band_settings_toggle.isChecked())
        self.band_settings_toggle.setVisible(show_detection)
        self.lane_style_toggle.setVisible(show_detection)
        self.lane_style_wrap.setVisible(show_detection and self.lane_style_toggle.isChecked())
        self.band_detect_wrap.setVisible(show_detection)
        has_table = name == 'lane_list'
        self.lane_table.setColumnHidden(1, show_detection)
        self.lane_table.setColumnHidden(2, show_detection)
        self.lane_table.setVisible(has_table)
        self.lane_settings_scroll.setSizePolicy(QSizePolicy.Preferred,
            QSizePolicy.Maximum if has_table else QSizePolicy.Expanding)
        self.lane_panel_layout.setStretch(0, 0 if has_table else 1)
        self.lane_panel_layout.setStretch(self.lane_panel_bottom_index, 0)
        self.lane_settings_scroll.widget().layout().invalidate()
        self.lane_settings_scroll.updateGeometry()
        self._update_lane_xrange_preview()
        if name == 'marker':
            self._update_marker_presets()
            self._update_marker_controls()

    def _lane_xrange(self):
        return [self.sp_lane_left.value(), self.sp_lane_right.value()] if self.chk_lane_xrange.isChecked() else None

    def _peak_area_settings(self):
        return PeakAreaSettings(method=self.peak_area_method.currentData(), loss=self.peak_fit_loss.currentData(),
                                **{k: s.value() for k, s in self.peak_fit_spins.items()})

    def _update_peak_fit_controls(self, *_):
        method = self.peak_area_method.currentData()
        self.peak_fit_box.setVisible(method in FIT_METHODS)
        for key, visible in (('robust_percent', self.peak_fit_loss.currentData() == 'soft_l1'),
                             ('mix_percent', method == 'pseudo_voigt')):
            spin = self.peak_fit_spins[key]
            self.peak_fit_form.labelForField(spin).setVisible(visible)
            spin.setVisible(visible)

    def _capture_peak_area_settings(self):
        return asdict(self._peak_area_settings())

    def _restore_peak_area_settings(self, saved):
        settings = PeakAreaSettings.from_dict(saved)
        self.peak_area_method.setCurrentIndex(AREA_METHODS.index(settings.method))
        self.peak_fit_loss.setCurrentIndex(self.peak_fit_loss.findData(settings.loss))
        for key, spin in self.peak_fit_spins.items():
            spin.setValue(getattr(settings, key))

    def _on_lane_xrange_changed(self, *_):
        self._update_lane_xrange_preview()
        self._on_document_value_changed()

    def _update_lane_xrange_preview(self):
        if self._orig is not None:
            for spin in (self.sp_lane_left, self.sp_lane_right):
                spin.blockSignals(True); spin.setMaximum(self._orig.width - 1); spin.blockSignals(False)
            if not self.chk_lane_xrange.isChecked():
                self.sp_lane_right.blockSignals(True); self.sp_lane_right.setValue(self._orig.width - 1); self.sp_lane_right.blockSignals(False)
        for spin in (self.sp_lane_left, self.sp_lane_right): spin.setEnabled(self.chk_lane_xrange.isChecked())
        self.gel.hrange = self._lane_xrange() if getattr(self, '_active_tool', None) in ('manual_lanes', 'lane_list') else None
        self.gel.update()

    def _set_focus_overlay(self, enabled):
        self.gel.focus_overlay = enabled
        self.gel.update()
        self._layout_settings.setValue('view/focus_overlay', enabled)
        self._layout_settings.sync()

    def _set_vertical_lane_names(self, enabled):
        self.gel.vertical_lane_names = enabled
        self.gel.update()
        self._layout_settings.setValue('view/vertical_lane_names', enabled)
        self._layout_settings.sync()

    def _update_marker_presets(self):
        previous = self.marker_preset_combo.currentData()
        self.marker_preset_combo.blockSignals(True)
        self.marker_preset_combo.clear()
        self.marker_preset_combo.addItem(tr('preset_manual_entry'), None)
        presets = load_marker_presets()
        project_preset = getattr(self, '_project_marker_preset', None)
        if project_preset is not None and project_preset not in presets:
            presets = [*presets, project_preset]
        for preset in presets:
            self.marker_preset_combo.addItem(preset['name'], preset)
            if previous and preset['name'] == previous['name']:
                self.marker_preset_combo.setCurrentIndex(self.marker_preset_combo.count() - 1)
        self.marker_preset_combo.blockSignals(False)

    def _on_prepared_marker_changed(self, *_):
        self._prepared_marker_pending = True
        self._update_marker_controls()
        self._suggest_marker_sensitivity()

    def _suggest_marker_sensitivity(self):
        preset = self.marker_preset_combo.currentData()
        row = self.sp_marker_lane.value() - 1
        if not preset or self._gray_orig is None or not 0 <= row < len(self.lanes): return
        lane = self.lanes[row]
        probe = Lane(lane.idx, lane.x1, lane.x2)
        top, bottom = self.gel.vrange or (None, None)
        current = self.sp_prom.value()
        for value in sorted({current, 1, *range(5, 101, 5)}, key=lambda v:(abs(v-current),v)):
            probe.analyze(self._gray_orig, band_prominence(value), self.sp_dist.value(),
                          threshold_pct=self.sl_band_thresh.value(), y_top=top, y_bot=bottom,
                          smear_max_px=self.sp_smear.value(), suppress_spots=self.chk_spots.isChecked())
            if probe.peaks is not None and len(probe.peaks) == len(preset['mw']):
                self.sp_prom.setValue(value)
                self.marker_setup_status.setText(tr('marker_candidate', value=value, count=len(probe.peaks)))
                return

    def _apply_prepared_marker(self):
        """Only exact, top-to-bottom matches may be applied unattended."""
        preset = self.marker_preset_combo.currentData()
        if preset is None or not self._prepared_marker_pending: return False
        row = self.sp_marker_lane.value() - 1
        if not 0 <= row < len(self.lanes): return False
        lane = self.lanes[row]
        if lane.peaks is None or len(lane.peaks) != len(preset['mw']): return False
        lane.kind = 'marker'; lane.marker_mw = list(preset['mw'])
        lane.marker_series = list(preset['mw'])
        self._prepared_marker_pending = False
        return True

    def _update_marker_review(self):
        if not hasattr(self, 'btn_marker_review'): return
        preset = self.marker_preset_combo.currentData()
        row = self.sp_marker_lane.value() - 1
        lane = self.lanes[row] if 0 <= row < len(self.lanes) else None
        pending = bool(preset and self._prepared_marker_pending and lane is not None
                       and lane.peaks is not None and not self._analysis_stale)
        self.marker_review_notice.setVisible(pending)
        self.btn_marker_review.setVisible(pending)
        if pending:
            self.marker_review_notice.setText(tr('marker_review_counts', name=lane.name,
                                                detected=len(lane.peaks), expected=len(preset['mw'])))
            self.btn_marker_review.setEnabled(len(lane.peaks) > 0)

    def _align_selected_marker(self):
        lane = self.gel.selected_lane
        if lane not in self.lanes:
            lane = next((l for l in self.lanes if l.kind == 'marker'), None)
        if lane is None:
            self.status.showMessage(tr('align_choose'), 4000)
            return
        self._open_marker_editor(lane, self.marker_preset_combo.currentData()
                                 if self._prepared_marker_pending and self.sp_marker_lane.value() == self.lanes.index(lane)+1
                                 else None)

    def _resolve_prepared_marker_here(self):
        row = self.sp_marker_lane.value() - 1
        if not 0 <= row < len(self.lanes) or self._analysis_stale: return
        lane = self.lanes[row]
        preset = self.marker_preset_combo.currentData()
        if preset and lane.peaks is not None and len(preset['mw']) == len(lane.peaks):
            self._apply_marker_editor(lane, preset['mw'])
        else:
            self._open_marker_editor(lane, preset)

    def _update_marker_controls(self):
        if not hasattr(self, 'marker_lane_combo'): return
        previous = self.marker_lane_combo.currentData()
        self.marker_lane_combo.blockSignals(True)
        self.marker_lane_combo.clear()
        for lane in self.lanes:
            self.marker_lane_combo.addItem(lane.name, (lane.x1, lane.x2))
        selected = next((i for i, lane in enumerate(self.lanes)
                         if lane is self.gel.selected_lane), None)
        if selected is None:
            selected = next((i for i, lane in enumerate(self.lanes)
                             if (lane.x1, lane.x2) == previous), None)
        if selected is None:
            selected = next((i for i, lane in enumerate(self.lanes)
                             if lane is self.gel.selected_lane or lane.kind == 'marker'), 0)
        if self._prepared_marker_pending:
            requested = self.sp_marker_lane.value() - 1
            selected = requested if requested < len(self.lanes) else -1
        self.marker_lane_combo.setCurrentIndex(selected if self.lanes else -1)
        self.marker_lane_combo.blockSignals(False)
        prepared = self.marker_preset_combo.currentData() is not None
        self.btn_marker_setup.setEnabled(bool(self.lanes) or (self._orig is not None and prepared))
        self.marker_lane_combo.setVisible(bool(self.lanes))
        self.sp_marker_lane.setVisible(not self.lanes or selected == -1)
        self.marker_number_label.setVisible(not self.lanes or selected == -1)
        self._on_marker_lane_changed(self.marker_lane_combo.currentIndex(), refreshing=True)

    def _on_marker_lane_changed(self, index, refreshing=False):
        lane = self.lanes[index] if 0 <= index < len(self.lanes) else None
        if lane is not None and not refreshing:
            self.sp_marker_lane.blockSignals(True); self.sp_marker_lane.setValue(index + 1)
            self.sp_marker_lane.blockSignals(False)
            if self.marker_preset_combo.currentData() is not None:
                self._prepared_marker_pending = True
        if getattr(self, '_active_tool', None) == 'marker':
            self.gel.selected_lane = lane
            self.gel.update()
        if lane is None:
            text = tr('marker_number_invalid', n=self.sp_marker_lane.value(), count=len(self.lanes)) if self.lanes else tr('marker_prepare_hint')
        elif lane.peaks is None or getattr(self, '_analysis_stale', False):
            text = tr('marker_setup_needs_detection')
        else:
            text = tr('marker_setup_detected', n=len(lane.peaks))
        self.marker_setup_status.setText(text)

    def _configure_marker_lane(self):
        row = self.marker_lane_combo.currentIndex()
        if not 0 <= row < len(self.lanes):
            if self.lanes: return  # never substitute the last lane for an invalid prepared number
            if self.marker_preset_combo.currentData() is not None and self._orig is not None:
                self._prepared_marker_pending = True
                self._select_ribbon_tool('manual_lanes')
            return
        combo = self.lane_table.cellWidget(row, 1)
        if self.lanes[row].peaks is not None and not self._analysis_stale:
            self._resolve_prepared_marker_here()
            return
        combo.setCurrentIndex(1)
        self._set_lane_kind(self.lanes[row], 1, combo)
        if self.lanes[row].kind == 'marker' and self.ribbon.current_stage() != 2:
            self._prepared_marker_pending = False

    def _build_tab_analysis(self):
        page = self._new_page(); v = QVBoxLayout(page); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(8)
        note = QLabel(tr("analysis_tab_note"))
        note.setStyleSheet(f"color:{MUTE};font-size:10px;"); note.setWordWrap(True)
        v.addWidget(note)

        self.mw_r2_label = QLabel(tr("mw_regression_placeholder"))
        self.mw_r2_label.setStyleSheet(
            f"color:{CYAN};font-size:11px;font-family:'DejaVu Sans Mono';")
        self.mw_r2_label.setWordWrap(True)
        v.addWidget(self.mw_r2_label)
        self.analysis_notice = QLabel(tr("analysis_empty"))
        self.analysis_notice.setWordWrap(True)
        self.analysis_notice.setStyleSheet(f"color:{CYAN};font-size:12px;padding:6px;")
        v.addWidget(self.analysis_notice)

        self.chk_mw_extrapolate = TickCheckBox(tr('mw_extrapolate'))
        self.chk_mw_extrapolate.setProperty('essentialHoverHelp', True)
        self.chk_mw_extrapolate.setToolTip(tr('mw_extrapolate_tip'))
        self.chk_mw_extrapolate.toggled.connect(self._on_mw_extrapolate)
        v.addWidget(self.chk_mw_extrapolate)
        self.result_lane_tabs = QTabBar()
        self.result_lane_tabs.setUsesScrollButtons(True)
        self.result_lane_tabs.setExpanding(False)
        self.result_lane_tabs.setElideMode(Qt.ElideRight)
        self.result_lane_tabs.addTab(tr('result_all_lanes'))
        self.result_lane_tabs.currentChanged.connect(self._filter_result_rows)
        v.addWidget(self.result_lane_tabs)
        self.result_table = ResultTable(0, 5)
        self.result_table.setHorizontalHeaderLabels([tr("result_col_sample"), tr("col_band"), tr("result_col_mw"), tr("col_intensity"), tr("col_volume")])
        self.result_table.verticalHeader().setVisible(False)
        self.result_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.result_table.verticalHeader().setDefaultSectionSize(30)
        for column, key in enumerate(('result_sample_tip', 'result_band_tip',
                                      'result_mw_tip', 'intensity_unit_hint', 'volume_unit_hint')):
            self.result_table.horizontalHeaderItem(column).setToolTip(tr(key))
        self.result_table.setStyleSheet(self._table_css())
        self.result_table.setEditTriggers(QTableWidget.NoEditTriggers)  # 요청#9: 결과는 편집 불가(읽기 전용)
        self.result_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.result_table.cellClicked.connect(self._on_result_cell_clicked)
        self.result_table.currentCellChanged.connect(lambda row, col, *_: self._on_result_cell_clicked(row, col))
        v.addWidget(self.result_table, 1)
        self.edit_result_lane = QPushButton(tr('edit_result_lane'))
        self.edit_result_lane.setStyleSheet(self._btn_css())
        self.edit_result_lane.clicked.connect(self._edit_lane_from_results)
        v.addWidget(self.edit_result_lane)
        # The table already scrolls vertically. Avoid a second scroll area
        # hiding columns instead of giving the result pane its minimum width.
        self.tabs.addTab(page, tr("tab_analysis"))
        self.analysis_tab = self.tabs.widget(self.tabs.count() - 1)

    def _build_tab_std(self):
        self._quant_candidates = {}
        self.quant_result_card = QFrame()
        self.quant_result_card.setStyleSheet(
            f"QFrame{{background:{INK3};border:1px solid {LINE2};border-radius:6px;}}"
            "QLabel{background:transparent;border:none;}"
        )
        card_layout = QVBoxLayout(self.quant_result_card)
        card_layout.setContentsMargins(8, 8, 8, 8)
        card_layout.setSpacing(6)
        card_header = QHBoxLayout()
        result_title = QLabel(tr('quant_result_title'))
        result_title.setStyleSheet(f"color:{CYAN};font-size:12px;font-weight:600;")
        card_header.addWidget(result_title)
        card_header.addStretch()
        self.quant_copy_result = QPushButton(tr('quant_copy_result'))
        self.quant_copy_result.setStyleSheet(self._btn_css())
        self.quant_copy_result.setEnabled(False)
        self.quant_copy_result.clicked.connect(self._copy_quant_result)
        card_header.addWidget(self.quant_copy_result)
        card_layout.addLayout(card_header)
        self.std_label = QLabel(tr("std_label_placeholder"))
        self.std_label.setTextFormat(Qt.PlainText)
        self.std_label.setStyleSheet(f"color:{MUTE};font-size:11px;")
        self.std_label.setWordWrap(True)
        self.std_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.std_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._std_scroll = QScrollArea()
        self._std_scroll.setWidgetResizable(True)
        self._std_scroll.setFrameShape(QFrame.NoFrame)
        self._std_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._std_scroll.setMaximumHeight(140)
        self._std_scroll.viewport().setStyleSheet("background:transparent;")
        self._std_scroll.setStyleSheet(
            f"QScrollArea{{background:transparent;border:none;}}"
            f"QScrollBar:vertical{{background:{INK1};width:8px;}}"
            f"QScrollBar::handle:vertical{{background:{INK4};border-radius:4px;min-height:20px;}}"
            f"QScrollBar::add-line,QScrollBar::sub-line{{height:0;}}"
        )
        self._std_scroll.setWidget(self.std_label)
        card_layout.addWidget(self._std_scroll)
        self._fit_result_scroll()
        self.quant_confirm_single_bsa = QPushButton()
        self.quant_confirm_single_bsa.setStyleSheet(self._btn_accent_css())
        self.quant_confirm_single_bsa.clicked.connect(self._confirm_single_band_bsa)
        self.quant_confirm_single_bsa.hide()
        card_layout.addWidget(self.quant_confirm_single_bsa)
        self.std_view = StdCurveView()
        self.std_view.setMinimumHeight(155)
        self.std_view.setMaximumHeight(175)
        self.std_view.hide()
        card_layout.addWidget(self.std_view)

        page = self._new_page()
        v = QVBoxLayout(page); v.setContentsMargins(10, 4, 10, 10); v.setSpacing(8)
        self.quant_lane_combo = QComboBox(); self.quant_lane_combo.setStyleSheet(self._combo_css())
        self.quant_lane_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quant_lane_combo.setMinimumContentsLength(8)
        self.quant_lane_combo.setToolTip(tr('quant_lane_tip'))
        self.quant_lane_combo.currentIndexChanged.connect(self._on_quant_lane_changed)
        v.addWidget(self.quant_lane_combo)
        self.quant_method = QComboBox()
        self.quant_method.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quant_method.setMinimumContentsLength(12)
        self.quant_method.addItem(tr('quant_peak_area'), 'peak_area')
        self.quant_method.addItem('ImageJ Measure · RawIntDen', 'raw')
        v.addWidget(self.quant_method)
        self.quant_method.currentIndexChanged.connect(self._on_document_value_changed)
        self.quant_method.currentIndexChanged.connect(lambda _: self._compute_std())
        self.quant_review = QTableWidget(0, 4)
        self.quant_review.setHorizontalHeaderLabels([tr(k) for k in
            ('quant_review_lane', 'quant_review_status_mw', 'quant_review_signal', 'quant_review_est')])
        self.quant_review.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.quant_review.verticalHeader().hide()
        self.quant_review.setEditTriggers(QTableWidget.NoEditTriggers)
        self.quant_review.setSelectionBehavior(QTableWidget.SelectRows)
        self.quant_review.setSelectionMode(QTableWidget.SingleSelection)
        self.quant_review.setMinimumHeight(156)
        self.quant_review.cellClicked.connect(self._focus_quant_row)
        v.addWidget(self.quant_review)
        self.quant_confirm = QPushButton(tr('quant_confirm'))
        self.quant_confirm.setStyleSheet(self._btn_accent_css())
        self.quant_confirm.clicked.connect(self._confirm_quant_candidates)
        self.quant_confirm.setEnabled(False)
        self.quant_cancel_review = QPushButton(tr('quant_cancel_review'))
        self.quant_cancel_review.clicked.connect(self._cancel_quant_candidates)
        self.quant_cancel_review.setEnabled(False)
        actions = QHBoxLayout()
        actions.addWidget(self.quant_confirm, 1)
        actions.addWidget(self.quant_cancel_review)
        v.addLayout(actions)
        self.quant_band = QComboBox()
        self.quant_band.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quant_band.setMinimumContentsLength(12)
        v.addWidget(self.quant_band)
        self.quant_band.activated[int].connect(self._choose_quant_band)
        self.quant_band_details = QLabel(); self.quant_band_details.setWordWrap(True)
        v.addWidget(self.quant_band_details)
        self.quant_sample_box = QGroupBox(tr('quant_sample_inputs'))
        self.quant_sample_box.setCheckable(True); self.quant_sample_box.setChecked(False)
        sample_body = QWidget(self.quant_sample_box)
        sample_form = QFormLayout(sample_body); sample_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        sample_form.setContentsMargins(0, 0, 0, 0)
        self.quant_load = CleanDoubleSpinBox(); self.quant_load.setDecimals(4)
        self.quant_load.setRange(0, 10000); self.quant_load.setSpecialValueText(tr('quant_unrecorded'))
        self.quant_dilution = CleanDoubleSpinBox(); self.quant_dilution.setDecimals(4)
        self.quant_dilution.setRange(0, 1000000); self.quant_dilution.setSpecialValueText(tr('quant_unrecorded'))
        self.quant_group = QLineEdit()
        self.quant_group.setPlaceholderText(tr('quant_group_hint'))
        sample_form.addRow(tr('quant_sample_load'), self.quant_load)
        sample_form.addRow(tr('quant_sample_dilution'), self.quant_dilution)
        sample_form.addRow(tr('quant_sample_group'), self.quant_group)
        save_sample = QPushButton(tr('quant_save_sample'))
        save_sample.clicked.connect(self._save_quant_sample_inputs)
        sample_form.addRow(save_sample)
        sample_layout = QVBoxLayout(self.quant_sample_box)
        sample_layout.setContentsMargins(4, 6, 4, 6)
        sample_layout.addWidget(sample_body)
        sample_body.hide()
        self.quant_sample_box.toggled.connect(sample_body.setVisible)
        v.addWidget(self.quant_sample_box)
        form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.bsa_concentration = CleanDoubleSpinBox()
        self.bsa_load = CleanDoubleSpinBox()
        for spin, label in ((self.bsa_concentration, 'BSA (mg/mL)'), (self.bsa_load, 'V (µL)')):
            spin.setDecimals(4); spin.setRange(-1, 10000); spin.setSpecialValueText(tr('quant_unrecorded'))
            spin.setValue(-1)
            form.addRow(label, spin)
            spin.valueChanged.connect(self._refresh_bsa_amount)
        v.addLayout(form)
        self.quant_amount = CleanDoubleSpinBox(); self.quant_amount.setRange(0, 100000000)
        self.quant_amount.setDecimals(8); self.quant_amount.setValue(1)
        self.quant_amount.setReadOnly(True)
        self.quant_amount.setSuffix(' μg'); self.quant_amount.setStyleSheet(self._spin_css())
        self.quant_amount.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.quant_amount.setToolTip(tr('quant_amount_tip'))
        form.addRow(tr('quant_mass'), self.quant_amount)
        btn_row = QHBoxLayout()
        self.quant_apply = QPushButton(tr('quant_assign')); self.quant_apply.setStyleSheet(self._btn_css())
        self.quant_apply.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.quant_apply.setToolTip(tr('quant_assign_tip'))
        self.quant_apply.clicked.connect(lambda: self._set_quant_standard(True))
        self.quant_remove = QPushButton(tr('quant_remove')); self.quant_remove.setStyleSheet(self._btn_css())
        self.quant_remove.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.quant_remove.setToolTip(tr('quant_remove_tip'))
        self.quant_remove.clicked.connect(lambda: self._set_quant_standard(False))
        btn_row.addWidget(self.quant_apply, 1)
        btn_row.addWidget(self.quant_remove, 1)
        v.addLayout(btn_row)
        v.addStretch()
        self.tabs.addTab(_PinnedScrollTab(self.quant_result_card, page), tr("tab_std"))

    def _fit_result_scroll(self):
        if not hasattr(self, '_std_scroll'): return
        width = max(220, self._std_scroll.viewport().width() - 6)
        height = self.std_label.heightForWidth(width)
        if height < 0: height = self.std_label.sizeHint().height()
        self._std_scroll.setFixedHeight(min(140, max(30, height + 6)))

    def _confirm_single_band_bsa(self):
        if getattr(self, '_analysis_stale', False): return
        confirmed = False
        for lane in self.lanes:
            if (lane.kind == 'bsa'
                    and self._quant_band_index(lane, lane.quant_peak_y) is None
                    and lane.peaks is not None and len(lane.peaks) == 1):
                lane.quant_peak_y = int(lane.peaks[0])
                confirmed = True
        if confirmed:
            self._commit_lanes()
            self._compute_std()

    def _copy_quant_result(self):
        QApplication.clipboard().setText(self.std_label.text())
        self.status.showMessage(tr('quant_result_copied'))

    def _sync_quant_controls(self):
        if not hasattr(self, 'quant_lane_combo'): return
        selected = self.gel.selected_lane
        index = self.lanes.index(selected) if selected in self.lanes else self.quant_lane_combo.currentIndex()
        signature = [(lane.name, lane.kind, lane.bsa_amount, lane.bsa_concentration, lane.bsa_load,
                      lane.quant_load, lane.quant_dilution, lane.quant_group) for lane in self.lanes]
        changed = signature != getattr(self, '_quant_lane_signature', None)
        if changed:
            self.quant_lane_combo.blockSignals(True)
            self.quant_lane_combo.clear()
            for lane in self.lanes:
                kind = tr('lane_kind_' + lane.kind)
                self.quant_lane_combo.addItem(f'{lane.name} · {kind}')
            self._quant_lane_signature = signature
            self.quant_lane_combo.blockSignals(False)
        index = min(max(index, 0), len(self.lanes) - 1)
        selection_changed = self.quant_lane_combo.currentIndex() != index
        self.quant_lane_combo.blockSignals(True)
        self.quant_lane_combo.setCurrentIndex(index)
        self.quant_lane_combo.blockSignals(False)
        lane = self.lanes[index] if index >= 0 else None
        self._sync_band_choice(lane)
        if lane is not None and (changed or selection_changed):
            self._load_bsa_inputs(lane)
            self._load_quant_sample_inputs(lane)
        if changed or getattr(self, '_active_tool', None) == 'quant_load':
            self._refresh_load_table()
        self.quant_lane_combo.setEnabled(bool(self.lanes))
        self.quant_amount.setEnabled(lane is not None and lane.kind in ('sample', 'bsa'))
        self._refresh_bsa_amount()
        self.quant_remove.setEnabled(lane is not None and lane.kind == 'bsa')
        self.quant_sample_box.setVisible(lane is not None and lane.kind == 'sample')
        self._sync_quant_preview(lane)

    def _load_bsa_inputs(self, lane):
        for spin, value in ((self.bsa_concentration, lane.bsa_concentration), (self.bsa_load, lane.bsa_load)):
            spin.blockSignals(True); spin.setValue(-1 if value is None else value); spin.blockSignals(False)
        self._refresh_bsa_amount()

    def _refresh_bsa_amount(self):
        if not hasattr(self, 'quant_apply'): return
        row = self.quant_lane_combo.currentIndex()
        lane = self.lanes[row] if 0 <= row < len(self.lanes) else None
        ready = self.bsa_concentration.value() >= 0 and self.bsa_load.value() > 0
        self.quant_amount.setValue(self.bsa_concentration.value() * self.bsa_load.value() if ready
                                   else lane.bsa_amount if lane is not None and lane.kind == 'bsa' else 0)
        self.quant_apply.setEnabled(ready and lane is not None and lane.kind in ('sample', 'bsa'))

    def _load_quant_sample_inputs(self, lane):
        self.quant_load.setValue(lane.quant_load or 0)
        self.quant_dilution.setValue(lane.quant_dilution or 0)
        self.quant_group.setText(lane.quant_group)

    def _save_quant_sample_inputs(self):
        row = self.quant_lane_combo.currentIndex()
        if not 0 <= row < len(self.lanes) or self.lanes[row].kind != 'sample': return
        lane = self.lanes[row]
        dilution = self.quant_dilution.value()
        if 0 < dilution < 1:
            self.status.showMessage(tr('quant_invalid_dilution')); return
        lane.quant_load = self.quant_load.value() or None
        lane.quant_dilution = dilution or None
        lane.quant_group = self.quant_group.text().strip()
        self._commit_lanes()
        self._compute_std()

    def _build_tab_quant_load(self):
        page = self._new_page()
        v = QVBoxLayout(page); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(8)
        top_box = QFrame()
        top_box.setStyleSheet(
            f"QFrame{{background:{INK3};border:1px solid {LINE2};border-radius:6px;}}"
            "QLabel{background:transparent;border:none;}"
        )
        top_layout = QVBoxLayout(top_box)
        top_layout.setContentsMargins(8, 8, 8, 8)
        top_layout.setSpacing(6)
        self.chk_equal_load = TickCheckBox(tr('quant_equal_load'))
        self.chk_equal_load.setStyleSheet(self._checkbox_css())
        top_layout.addWidget(self.chk_equal_load)
        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel(tr('quant_equal_load_vol')))
        self.sp_equal_load = CleanDoubleSpinBox()
        self.sp_equal_load.setDecimals(4)
        self.sp_equal_load.setRange(0.0001, 10000)
        self.sp_equal_load.setValue(10)
        self.sp_equal_load.setSuffix(' µL')
        self.sp_equal_load.setStyleSheet(self._spin_css())
        self.sp_equal_load.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        vol_row.addWidget(self.sp_equal_load, 1)
        self.btn_apply_equal_load = QPushButton(tr('quant_apply_equal_load'))
        self.btn_apply_equal_load.setStyleSheet(self._btn_accent_css())
        vol_row.addWidget(self.btn_apply_equal_load)
        top_layout.addLayout(vol_row)
        v.addWidget(top_box)

        hint = QLabel(tr('quant_load_table_hint'))
        hint.setStyleSheet(f"color:{MUTE};font-size:11px;")
        hint.setWordWrap(True)
        v.addWidget(hint)

        self.load_table = QTableWidget(0, 4)
        self.load_table.setHorizontalHeaderLabels([tr(k) for k in (
            'quant_load_col_lane', 'quant_load_col_vol', 'quant_load_col_factor', 'quant_load_col_mass')])
        self.load_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.load_table.verticalHeader().hide()
        self.load_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.load_table.setSelectionMode(QTableWidget.NoSelection)
        self.load_table.setMinimumHeight(220)
        v.addWidget(self.load_table, 1)
        self._loading_load_table = False
        self.chk_equal_load.toggled.connect(self._on_equal_load_toggled)
        self.btn_apply_equal_load.clicked.connect(self._apply_equal_load)
        self.sp_equal_load.editingFinished.connect(
            lambda: self._apply_equal_load() if self.chk_equal_load.isChecked() else None)
        self._add_tab(page, tr('tool_quant_load'))

    def _on_equal_load_toggled(self, checked):
        if checked:
            self._apply_equal_load()
        else:
            self._on_document_value_changed()
            self._refresh_load_table()

    def _apply_equal_load(self, *_):
        if not hasattr(self, 'chk_equal_load'):
            return
        if not self.chk_equal_load.isChecked():
            self.chk_equal_load.blockSignals(True)
            self.chk_equal_load.setChecked(True)
            self.chk_equal_load.blockSignals(False)
        vol = self.sp_equal_load.value()
        changed = False
        stale = getattr(self, '_analysis_stale', False)
        for lane in self.lanes:
            if lane.kind == 'bsa':
                lane.bsa_load = vol
                if lane.bsa_concentration is not None:
                    lane.bsa_amount = lane.bsa_concentration * vol
                if (not stale and self._quant_band_index(lane, lane.quant_peak_y) is None
                        and lane.peaks is not None and len(lane.peaks) == 1):
                    lane.quant_peak_y = int(lane.peaks[0])
                changed = True
            elif lane.kind == 'sample':
                lane.quant_load = vol
                if lane.quant_dilution is None:
                    lane.quant_dilution = 1.0
                changed = True
        self._on_document_value_changed()
        if changed:
            self._commit_lanes()
        self._refresh_load_table()
        self._sync_quant_controls()
        self._compute_std()

    def _refresh_load_table(self):
        if not hasattr(self, 'load_table'):
            return
        self._loading_load_table = True
        try:
            table = self.load_table
            table.setRowCount(0)
            equal = self.chk_equal_load.isChecked()
            lanes = sorted((l for l in self.lanes if l.kind in ('sample', 'bsa')), key=lambda l: l.kind != 'bsa')
            for lane in lanes:
                row = table.rowCount()
                table.insertRow(row)
                table.setRowHeight(row, 34)
                tag = f"{lane.name} [BSA]" if lane.kind == 'bsa' else lane.name
                name_item = QTableWidgetItem(tag)
                name_item.setToolTip(tag)
                name_item.setData(Qt.UserRole, lane)
                table.setItem(row, 0, name_item)

                vol_spin = CleanDoubleSpinBox()
                vol_spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
                vol_spin.setDecimals(4)
                vol_spin.setRange(0, 10000)
                vol_spin.setSpecialValueText('—')
                vol_val = lane.bsa_load if lane.kind == 'bsa' else lane.quant_load
                vol_spin.setValue(0 if vol_val is None else float(vol_val))
                vol_spin.setEnabled(not equal)
                vol_spin.valueChanged.connect(
                    lambda val, ln=lane, r=row: self._on_load_table_changed(ln, 'vol', val, r))
                vol_spin.editingFinished.connect(self._commit_load_table)
                table.setCellWidget(row, 1, vol_spin)

                fac_spin = CleanDoubleSpinBox()
                fac_spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
                fac_spin.setDecimals(4)
                if lane.kind == 'bsa':
                    fac_spin.setRange(-1, 10000)
                    fac_spin.setSpecialValueText('—')
                    fac_spin.setValue(-1 if lane.bsa_concentration is None else float(lane.bsa_concentration))
                else:
                    fac_spin.setRange(0, 1000000)
                    fac_spin.setSpecialValueText('—')
                    fac_spin.setValue(0 if lane.quant_dilution is None else float(lane.quant_dilution))
                fac_spin.valueChanged.connect(
                    lambda val, ln=lane, r=row: self._on_load_table_changed(ln, 'factor', val, r))
                fac_spin.editingFinished.connect(self._commit_load_table)
                table.setCellWidget(row, 2, fac_spin)

                mass_txt = f"{lane.bsa_amount:g}" if lane.kind == 'bsa' and not self._bsa_pending(lane) else '—'
                mass_item = QTableWidgetItem(mass_txt)
                mass_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                table.setItem(row, 3, mass_item)
        finally:
            self._loading_load_table = False

    def _on_load_table_changed(self, lane, field, value, row):
        if getattr(self, '_loading_load_table', False) or lane not in self.lanes:
            return
        if lane.kind == 'bsa':
            if field == 'vol':
                lane.bsa_load = value if value > 0 else None
            else:
                lane.bsa_concentration = value if value >= 0 else None
            if lane.bsa_concentration is not None and lane.bsa_load is not None and lane.bsa_load > 0:
                lane.bsa_amount = lane.bsa_concentration * lane.bsa_load
                if (not getattr(self, '_analysis_stale', False)
                        and self._quant_band_index(lane, lane.quant_peak_y) is None
                        and lane.peaks is not None and len(lane.peaks) == 1):
                    lane.quant_peak_y = int(lane.peaks[0])
            mass_item = self.load_table.item(row, 3)
            if mass_item is not None:
                mass_item.setText(f"{lane.bsa_amount:g}" if not self._bsa_pending(lane) else '—')
        elif lane.kind == 'sample':
            if field == 'vol':
                lane.quant_load = value if value > 0 else None
            else:
                lane.quant_dilution = value if value >= 1 else None
        self._load_table_dirty = True

    def _commit_load_table(self):
        if getattr(self, '_loading_load_table', False) or not getattr(self, '_load_table_dirty', False):
            return
        self._load_table_dirty = False
        self._commit_lanes()
        self._sync_quant_controls()
        self._compute_std()

    def _sync_band_choice(self, lane):
        self.quant_band.clear()
        state = self._quant_band_state(lane)
        self.quant_band.addItem(tr(state), None)
        self.quant_band.setEnabled(bool(lane is not None and lane.kind in ('sample', 'bsa') and
                                       lane.peaks is not None and len(lane.peaks) and
                                       not getattr(self, '_analysis_stale', False)))
        if lane is None or lane.peaks is None: return
        for i, y in enumerate(lane.peaks):
            self.quant_band.addItem(f'#{i+1} · {self._quant_mw_text(lane, i)} · y={int(y)} px', int(y))
        selected_y = self._quant_candidates.get(lane, lane.quant_peak_y)
        self.quant_band.setCurrentIndex(max(0, self.quant_band.findData(selected_y)) if selected_y is not None else 0)

    def _choose_quant_band(self, index):
        row = self.quant_lane_combo.currentIndex()
        if not 0 <= row < len(self.lanes) or getattr(self, '_analysis_stale', False): return
        lane = self.lanes[row]
        if lane.kind not in ('sample', 'bsa'): return
        y = self.quant_band.itemData(index)
        if self._quant_candidates:
            if y is None: self._quant_candidates.pop(lane, None)
            else: self._quant_candidates[lane] = y
            self._compute_std()
            return
        lane.quant_peak_y = y
        self._commit_lanes()
        self._compute_std()

    @staticmethod
    def _quant_band_index(lane, y):
        if y is None or lane.peaks is None: return None
        matches = np.flatnonzero(np.asarray(lane.peaks) == y)
        return int(matches[0]) if len(matches) == 1 else None

    @staticmethod
    def _quant_mw_text(lane, index):
        mw = lane.mw[index] if index < len(lane.mw) else None
        return '—' if mw is None else f'{mw:.1f} kDa'

    def _quant_band_state(self, lane):
        if lane is None or lane.kind == 'marker': return 'quant_pick_band'
        if lane.kind == 'hidden': return 'lane_kind_hidden'
        if getattr(self, '_analysis_stale', False): return 'workflow_stale_hint'
        if lane.peaks is None or not len(lane.peaks): return 'quant_no_band'
        if lane in self._quant_candidates: return 'quant_candidate'
        if self._quant_band_index(lane, lane.quant_peak_y) is not None: return 'quant_confirmed'
        if len(lane.peaks) == 1: return 'quant_single_candidate'
        return 'quant_pick_band'

    def _stage_quant_band(self, lane, index):
        if (getattr(self, '_analysis_stale', False) or lane not in self.lanes or lane.kind not in ('sample', 'bsa')
                or lane.peaks is None or not 0 <= index < len(lane.peaks)):
            return
        y = int(lane.peaks[index])
        if lane.kind == 'bsa':
            anchor_mw = lane.mw[index] if index < len(lane.mw) else None
            for other in self.lanes:
                if (other is lane or other in self._quant_candidates or other.kind != 'bsa'
                        or other.peaks is None or not len(other.peaks)
                        or self._quant_band_index(other, other.quant_peak_y) is not None):
                    continue
                if anchor_mw and any(mw and mw > 0 for mw in other.mw):
                    options = [(abs(np.log(mw / anchor_mw)), i) for i, mw in enumerate(other.mw)
                               if mw and mw > 0 and i < len(other.peaks)]
                    if not options: continue
                    distance, nearest = min(options)
                    if distance > np.log(1.10): continue
                else:
                    distances = np.abs(other.peaks - y)
                    nearest = int(np.argmin(distances))
                    if distances[nearest] > max(3, len(lane.profile) * .03): continue
                self._quant_candidates[other] = int(other.peaks[nearest])
        self._quant_candidates[lane] = y
        self.gel.selected_lane = lane
        self._on_gel_lane_selected(lane)
        self._compute_std()

    def _confirm_quant_candidates(self):
        if getattr(self, '_analysis_stale', False): return
        confirmed = False
        for lane, y in self._quant_candidates.items():
            if lane in self.lanes and lane.kind != 'marker' and self._quant_band_index(lane, y) is not None:
                lane.quant_peak_y = y
                confirmed = True
        self._quant_candidates.clear()
        if confirmed: self._commit_lanes()
        self._compute_std()

    def _cancel_quant_candidates(self):
        self._quant_candidates.clear()
        self._compute_std()

    def _focus_quant_row(self, row, *_):
        item = self.quant_review.item(row, 0)
        lane = item.data(Qt.UserRole) if item else None
        if lane in self.lanes:
            self.gel.selected_lane = lane
            self._on_gel_lane_selected(lane)

    def _refresh_quant_review(self, estimates=None):
        table = self.quant_review
        sig_key = 'quant_review_signal_raw' if self.quant_method.currentData() == 'raw' else 'quant_review_signal'
        hdr = table.horizontalHeaderItem(2)
        if hdr is not None:
            hdr.setText(tr(sig_key))
        table.setRowCount(0)
        for lane in sorted((l for l in self.lanes if l.kind in ('sample','bsa')), key=lambda l: l.kind != 'bsa'):
            row = table.rowCount(); table.insertRow(row)
            name = lane.name
            if lane.kind == 'bsa':
                name = f'{lane.name}\n' + (tr('quant_bsa_unentered') if self._bsa_pending(lane)
                                           else f'{lane.bsa_amount:g} µg')
            i = self._quant_preview_index(lane)
            status = tr(self._quant_band_state(lane))
            mw_txt = '—' if i is None else self._quant_mw_text(lane, i)
            status_mw = f'{status}\n{mw_txt}' if (i is not None and mw_txt != '—') else status
            vals = lane.peak_volume if self.quant_method.currentData() == 'raw' else lane.peak_area
            sig_txt = '—' if i is None or vals is None or i >= len(vals) or not np.isfinite(vals[i]) else f'{vals[i]:.1f}'
            if lane.kind == 'bsa':
                est_txt = tr('quant_review_std_tag')
            elif estimates and lane in estimates:
                est_txt = estimates[lane]
            else:
                est_txt = '—'
            cells = (name, status_mw, sig_txt, est_txt)
            table.setRowHeight(row, 42 if any('\n' in c for c in cells) else 30)
            for c, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if c == 0:
                    item.setToolTip(value)
                    item.setData(Qt.UserRole, lane)
                elif c == 3 and estimates and lane in estimates and value not in ('—', tr('quant_outside')):
                    item.setForeground(QColor(CYAN))
                table.setItem(row, c, item)
            if lane is self.gel.selected_lane: table.selectRow(row)
        self.quant_confirm.setEnabled(bool(self._quant_candidates) and not getattr(self, '_analysis_stale', False))
        self.quant_cancel_review.setEnabled(bool(self._quant_candidates))
        index = self.quant_lane_combo.currentIndex()
        lane = self.lanes[index] if 0 <= index < len(self.lanes) else None
        self._sync_band_choice(lane)
        self._sync_quant_preview(lane)

    def _quant_preview_index(self, lane):
        if getattr(self, '_analysis_stale', False) or lane.peaks is None: return None
        index = self._quant_band_index(lane, self._quant_candidates.get(lane, lane.quant_peak_y))
        return 0 if index is None and len(lane.peaks) == 1 else index

    def _sync_quant_preview(self, lane):
        tool = getattr(self, '_active_tool', None)
        if tool != 'quant':
            self.gel.quant_candidates = set()
            self.profile.set_quant_band(self.gel.selected_band
                                       if tool == 'results' and not getattr(self, '_analysis_stale', False) else None)
            return
        self.gel.quant_candidates = {(l, i) for l, y in self._quant_candidates.items()
                                     if l in self.lanes and (i := self._quant_band_index(l, y)) is not None}
        i = self._quant_preview_index(lane) if lane is not None and lane.kind in ('sample', 'bsa') else None
        self.gel.selected_band = (lane, i) if i is not None else None
        self.gel.update()
        self.profile.set_quant_band(self.gel.selected_band if self.quant_method.currentData() != 'raw' else None)
        if lane is None:
            self.quant_band_details.clear(); return
        text = tr('quant_review_details', status=tr(self._quant_band_state(lane)), width=lane.x2-lane.x1+1)
        if i is not None and lane.peak_bounds is not None and i < len(lane.peak_bounds):
            top, bottom = lane.peak_bounds[i]
            text += ' · ' + tr('quant_review_region', top=top, bottom=bottom)
            if self.quant_method.currentData() == 'peak_area' and lane.peak_area is not None and not np.isfinite(lane.peak_area[i]):
                text += ' · ' + tr('peak_fit_failed')
        self.quant_band_details.setText(text)

    def _selected_volume(self, lane):
        values = lane.peak_volume if self.quant_method.currentData() == 'raw' else lane.peak_area
        if lane.peaks is None or values is None or len(values) != len(lane.peaks): return None
        index = self._quant_band_index(lane, lane.quant_peak_y)
        return float(values[index]) if index is not None and np.isfinite(values[index]) else None

    def _on_quant_lane_changed(self, index):
        if 0 <= index < len(self.lanes):
            self._on_gel_lane_selected(self.lanes[index])
            self._load_bsa_inputs(self.lanes[index])
            self._load_quant_sample_inputs(self.lanes[index])
            self._sync_band_choice(self.lanes[index])
            self.gel.update()

    @staticmethod
    def _bsa_pending(lane):
        """A lane typed as BSA whose concentration, volume and amount were
        never entered. It must not silently count as a 0 ug blank."""
        return (lane.kind == 'bsa' and lane.bsa_concentration is None
                and lane.bsa_load is None and not lane.bsa_amount)

    def _focus_pending_bsa_lane(self):
        """Open BSA quantitation on a lane that still needs its amounts."""
        selected = self.gel.selected_lane
        if selected in self.lanes and self._bsa_pending(selected): return
        first = next((lane for lane in self.lanes if self._bsa_pending(lane)), None)
        if first is not None:
            self.gel.selected_lane = first
            self._on_gel_lane_selected(first)

    def _advance_to_pending_bsa(self, after):
        """After applying one BSA lane, continue with the next unentered one."""
        count = len(self.lanes)
        for step in range(1, count):
            index = (after + step) % count
            if self._bsa_pending(self.lanes[index]):
                self.quant_lane_combo.setCurrentIndex(index)
                return

    def _set_quant_standard(self, enabled):
        index = self.quant_lane_combo.currentIndex()
        if not 0 <= index < len(self.lanes): return
        lane = self.lanes[index]
        if lane.kind not in ('sample', 'bsa'): return
        if enabled and (self.bsa_concentration.value() < 0 or self.bsa_load.value() <= 0): return
        lane.kind = 'bsa' if enabled else 'sample'
        if enabled:
            lane.bsa_concentration = self.bsa_concentration.value()
            lane.bsa_load = self.bsa_load.value()
            lane.bsa_amount = self.quant_amount.value()
            if (not getattr(self, '_analysis_stale', False)
                    and self._quant_band_index(lane, lane.quant_peak_y) is None
                    and lane.peaks is not None and len(lane.peaks) == 1):
                lane.quant_peak_y = int(lane.peaks[0])
        self._commit_lanes()
        self._on_gel_lane_selected(self.lanes[index])
        if enabled: self._advance_to_pending_bsa(index)

    def _build_tab_memo(self):
        """정량 탭 바로 옆의 독립 탭 — 프로젝트 저장 시 함께 저장되는
        자유 메모. 처음엔 정량 탭 안에 끼워 넣었는데, 별도 탭으로
        분리해달라는 피드백이 있어 옮겼다."""
        page = self._new_page(); v = QVBoxLayout(page); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(8)
        hint = QLabel(tr("project_memo_placeholder"))
        hint.setStyleSheet(f"color:{MUTE};font-size:10px;"); hint.setWordWrap(True)
        v.addWidget(hint)
        self.memo_edit = QTextEdit()
        self.memo_edit.setPlaceholderText(tr("project_memo_placeholder"))
        self.memo_edit.setStyleSheet(
            f"QTextEdit{{background:{INK1};color:{INKT};border:1px solid {LINE};"
            f"border-radius:6px;padding:6px;font-size:11px;}}")
        self.memo_edit.textChanged.connect(self._on_memo_changed)
        v.addWidget(self.memo_edit, 1)
        self._add_tab(page, tr("project_memo_label"))

    def _commit_lanes(self, *, synced=False):
        """레인 구성(개수/경계/이름/종류/마커값)을 되돌리기 스택에 한
        단계로 기록한다. 분석 결과(peaks 등)는 포함하지 않는다 — 어차피
        레인이 바뀌면 결과는 무효화되고, 복원 후 다시 '밴드 분석 실행'을
        누르면 똑같이 재계산되기 때문(Lane.to_dict와 같은 설계)."""
        if self._orig is None:
            return
        self._record_op("lanes", {"lanes": [l.to_dict() for l in self.lanes]}, lanes_synced=synced)

    def _snapshot_lanes_baseline(self):
        """현재 레인 구성을 '이 세션의 lanes 기록 없음' 기준값으로 저장한다.
        _reset_session_state(새 이미지 시작 — 보통 빈 리스트)와
        open_project(저장된 레인 복원) 직후에 호출한다."""
        self._lanes_pristine = [l.to_dict() for l in self.lanes]

    def _apply_lanes_snapshot(self, snapshot):
        """되돌리기/다시하기로 적용 위치가 바뀐 뒤, 그 시점의 레인 구성을
        복원한다. Lane.to_dict()/from_dict()는 분석 결과(peaks 등)를 담지
        않으므로(프로젝트 저장용 설계 — 위 docstring 참고), 경계(x1,x2)가
        기존 레인과 그대로인 것만 분석 결과를 이어받는다. 경계가 바뀐
        레인은 그 결과가 더는 유효하지 않으므로 비워서(다시 분석 필요)
        기존 동작을 유지한다.

        이 구분이 필요한 이유: _commit_lanes()는 레인 '경계'가 안 바뀐
        커밋(예: 마커 종류/MW만 바꾸는 _edit_marker)에서도 호출되는데,
        화면 동기화가 필요하면 _record_op가 이 함수를 직접 호출한다.
        예전엔 무조건 분석 결과를 비워서, 마커 MW를 지정해
        방금 계산한 결과가 커밋 직후 바로 사라지는 문제가 있었다(실사용
        중 확인: peaks가 None이 되고 레인 객체 자체가 새로 바뀜)."""
        if not hasattr(self, "lane_table"):
            return   # UI가 아직 만들어지기 전(이론상 도달 안 함) 방어
        self._close_marker_editor()
        self._quant_candidates.clear()
        dicts = snapshot["lanes"] if snapshot is not None else self._lanes_pristine
        old_by_geom = {(l.x1, l.x2): l for l in self.lanes}
        new_lanes = []
        for d in dicts:
            lane = Lane.from_dict(d)
            old = old_by_geom.get((lane.x1, lane.x2))
            # Handles mutate the lane in place before history is committed.
            # Its current span alone does not identify its measured pixels.
            if old is not None and old.analysis_key is not None and old.analysis_key[0] != (lane.x1, lane.x2):
                old = None
            if old is None and any(l.peaks is not None for l in self.lanes):
                self._analysis_stale = True
            if old is not None and (old.manual_bands != lane.manual_bands or
                                    old.excluded_peaks != lane.excluded_peaks):
                self._analysis_stale = True
                old = None
            if old is not None:
                lane.analysis_key = old.analysis_key
                lane.profile = old.profile
                lane.peaks = old.peaks
                lane.peak_area = old.peak_area
                lane.peak_volume = old.peak_volume
                lane.peak_prom = old.peak_prom
                lane.peak_bounds = old.peak_bounds
                lane.covered_peaks = old.covered_peaks
                lane.quant_traces = old.quant_traces
                lane.peak_baseline = old.peak_baseline
                lane.n_smear = old.n_smear
                lane.mw = old.mw
                lane._mw_key = getattr(old, '_mw_key', None)
            new_lanes.append(lane)
        self.lanes = new_lanes
        self.gel.set_lanes(self.lanes)
        # profile/결과표도 위와 같은 이유로 무조건 비우지 않는다 — ProfileView.set_lanes는
        # profile이 None인 레인을 알아서 걸러내고, _refresh_results()도 peaks가 None인
        # 레인은 건너뛰므로, 경계가 안 바뀐 레인의 보존된 결과는 그대로 다시 보여주고
        # 진짜 무효화된(경계가 바뀐) 레인은 자연히 빈 채로 나온다.
        self.profile.set_lanes(self.lanes)
        self._compute_mw()
        self._refresh_results()
        self._rebuild_lane_table()

    def _toggle_lane_mode(self, on):
        self._set_exclusive_mode("lane", on)
        self.btn_lane.setText(tr("btn_manual_lane_on") if on else tr("btn_manual_lane_off"))

    def _on_lane_added(self, x1, x2):
        if self._gray_orig is None:
            return False
        width = self._gray_orig.shape[1]
        x1, x2 = sorted((max(0, min(width - 1, int(x1))), max(0, min(width - 1, int(x2)))))
        if not valid_lane_spans([(item.x1, item.x2) for item in self.lanes] + [(x1, x2)], width):
            self.status.showMessage(tr('status_lane_overlap'), 7000)
            return False
        lane = Lane(len(self.lanes), x1, x2)
        self.lanes.append(lane)
        self._renumber_lanes()
        self._commit_lanes()
        self.status.showMessage(tr("status_lane_added", name=lane.name, x1=x1, x2=x2))
        return True

    def _on_lane_edge_changed(self):
        """레인 경계를 드래그해 폭을 조정하거나, 레인 라벨을 드래그해 위치를
        옮긴 뒤 호출. 레인 구성이 바뀌었으므로 기존 밴드 분석 결과는 무효화한다."""
        selected = self.gel.selected_lane
        row = self.lanes.index(selected) if selected in self.lanes else None
        self.gel.selected_band = None
        self._analysis_stale = True
        self._commit_lanes()
        if row is not None:
            self._on_gel_lane_selected(self.lanes[row])
        self.status.showMessage(tr("status_lane_changed_reanalyze"))

    def _lane_widths_at(self, percent):
        spans = [(lane.x1, lane.x2) for lane in self.lanes]
        width = 0 if self._gray_orig is None else self._gray_orig.shape[1]
        return resize_lane_spans(spans, width, percent)

    def _show_lane_width_note(self, percent, limited):
        text = tr('lane_width_preview', percent=percent)
        if limited:
            text += ' · ' + tr('lane_width_limited', count=limited)
        self.lane_width_note.setText(text)

    def _preview_lane_width(self, percent):
        spans, limited = self._lane_widths_at(percent)
        self.gel.lane_width_preview = spans
        self._show_lane_width_note(percent, limited)
        self.gel.update()

    def _clear_lane_width_preview(self):
        self.gel.lane_width_preview = None
        self._show_lane_width_note(100, 0)
        self.gel.update()

    def _apply_lane_width(self, percent):
        self._clear_lane_width_preview()
        self.lane_width_slider.blockSignals(True)
        self.lane_width_slider.setValue(100)
        self.lane_width_slider.blockSignals(False)
        spans, limited = self._lane_widths_at(percent)
        if spans is not None and spans != [(lane.x1, lane.x2) for lane in self.lanes]:
            for lane, (left, right) in zip(self.lanes, spans):
                lane.x1, lane.x2 = left, right
            self._on_lane_edge_changed()
        if limited:
            self.status.showMessage(tr('lane_width_limited', count=limited))

    def _lanes_from_reference(self):
        if self._gray_orig is None:
            self._info(tr('no_image_title'), tr('no_image_msg'))
            return
        reference = self.gel.selected_lane
        if reference not in self.lanes:
            markers = [lane for lane in self.lanes if lane.kind == 'marker']
            reference = markers[0] if len(markers) == 1 else self.lanes[0] if len(self.lanes) == 1 else None
        if reference is None:
            self._info(tr('reference_lanes_title'), tr('reference_lanes_choose'))
            return
        count = self.sp_lane_n.value()
        ordered = sorted(self.lanes, key=lambda lane: lane.x1)
        slot = ordered.index(reference) if len(ordered) == count else None
        spans = regular_lane_spans((reference.x1, reference.x2), count,
                                   self._gray_orig.shape[1], slot)
        if spans is None:
            self._info(tr('reference_lanes_title'), tr('reference_lanes_no_fit'))
            return
        reference_data = reference.to_dict()
        old_data = [lane.to_dict() for lane in ordered] if len(ordered) == count else None
        self._clear_lanes()
        for i, (left, right) in enumerate(spans):
            data = dict(old_data[i]) if old_data is not None else None
            if (left, right) == (reference.x1, reference.x2):
                data = dict(reference_data)
            if data is None:
                lane = Lane(i, left, right)
            else:
                data.update(x1=left, x2=right)
                lane = Lane.from_dict(data)
            self.lanes.append(lane)
        self._renumber_lanes()
        self.gel.set_lanes(self.lanes)
        self._commit_lanes()
        self._mark_analysis_stale()
        self.gel.selected_lane = next(lane for lane in self.lanes
                                      if (lane.x1, lane.x2) == (reference.x1, reference.x2))
        self.gel.update()
        self.status.showMessage(tr('status_reference_lanes', n=count,
                                    width=reference.x2 - reference.x1 + 1))

    def _on_lane_count_return(self):
        # Parse freshly typed text before detecting; returnPressed fires first.
        self.sp_lane_n.interpretText()
        if self._gray_orig is not None:
            self._auto_lanes()

    def _auto_lanes(self, *, use_marker=False):
        """배경 보정 및 행별 정규화한 신호에서 레인 경계를 자동 검출.
        레인 개수를 폭으로 균등 분할한 뒤 경계를 신호가 약한 지점(골)으로
        살짝 보정한다 — 항상 정확히 N개가 나오는 게 목표이며, 세밀한 경계는
        레인 모드에서 드래그로 다듬는 걸 전제로 한다.

        예전엔 개수를 안 정하고도 돌릴 수 있었는데(전역/지역 임계값으로
        레인을 스스로 찾는 방식), 실제 젤 사진에서는 신호가 약한 레인이
        배경으로 오인돼 절반도 못 잡는 경우가 흔해 사실상 못 쓸 수준이었다
        (실제 이미지로 확인: 15개 중 4~6개만 검출). 레인 개수는 촬영한
        사람이 이미 알고 있는 값이라 입력을 아예 필수로 바꿔 그 불안정한
        경로 자체를 없앴다."""
        if self._gray_orig is None:
            self._info(tr("no_image_title"), tr("no_image_msg")); return
        W = self._gray_orig.shape[1]
        n_target = len(self.lanes) if use_marker else self.sp_lane_n.value()
        left, right = self._lane_xrange() or (0, W - 1)
        if not 0 <= left <= right < W or right - left + 1 < 2 * n_target:
            self._info(tr('detect_fail_title'), tr('lane_xrange_invalid'))
            return
        W = right - left + 1
        sub_gray = suppress_lane_bubbles(self._gray_orig[:, left:right + 1], n_target)
        sensitivity = self.sp_lane_sensitivity.value()
        sm = lane_boundary_signal(sub_gray, n_target, self.gel.vrange,
                                  sensitivity=sensitivity)
        if sm.max() <= 0:
            self._info(tr("detect_fail_title"), tr("detect_fail_no_signal")); return
        spans = self._split_lanes_by_count(sm, n_target, W)
        if spans is None or not valid_lane_spans(spans, W, count=n_target, contiguous=True):
            self._info(tr("detect_fail_title"), tr("detect_fail_count_msg", n=n_target))
            return
        spans = signal_lane_spans(sm, spans, independent=True,
                                  gray=sub_gray, yrange=self.gel.vrange,
                                  sensitivity=sensitivity, refine_comb=True)
        if spans is None:
            self._info(tr('detect_fail_title'), tr('detect_fail_count_msg', n=n_target))
            return
        if use_marker:
            ordered = sorted(self.lanes, key=lambda lane: lane.x1)
            fixed = {i: (lane.x1 - left, lane.x2 - left)
                     for i, lane in enumerate(ordered) if lane.kind == 'marker'}
            selected = self.gel.selected_lane
            if not fixed or (len(fixed) > 1 and not any(ordered[i] is selected for i in fixed)):
                self.status.showMessage(tr('marker_grid_choose'))
                return
            anchor = next(i for i in fixed if len(fixed) == 1 or ordered[i] is selected)
            # Keep the pitch estimate independent of faint-edge sensitivity.
            spacing = sm if sensitivity == 50 else lane_boundary_signal(
                sub_gray, n_target, self.gel.vrange, sensitivity=50)
            fitted = marker_grid_spans(sub_gray, spacing, spans, fixed, anchor,
                                       self.gel.vrange, sensitivity)
            if fitted is None:
                self.status.showMessage(tr('marker_grid_invalid'))
                return
            updated = [(a + left, b + left) for a, b in fitted]
            if updated == [(lane.x1, lane.x2) for lane in ordered]:
                self.status.showMessage(tr('marker_grid_unchanged'))
                return
            for lane, (a, b) in zip(ordered, updated):
                lane.x1, lane.x2 = a, b
            self.gel.selected_lane = ordered[anchor]
            self._on_lane_edge_changed()
            return
        spans = [(a + left, b + left) for a, b in spans]

        previous_lanes = sorted(self.lanes, key=lambda lane: lane.x1)
        metadata = [lane.to_dict() for lane in previous_lanes] if len(previous_lanes) == len(spans) else []
        # Build the full list before replacing the table. Intermediate states
        # used to create 1 + 2 + ... + N rows of Qt widgets.
        if not valid_lane_spans(spans, self._gray_orig.shape[1], count=n_target):
            self._info(tr('detect_fail_title'), tr('detect_fail_count_msg', n=n_target))
            return
        self._clear_lanes(rebuild=False)
        self.lanes = [Lane(i, int(a), int(b)) for i, (a, b) in enumerate(spans)]
        self._renumber_lanes()
        for lane, saved in zip(self.lanes, metadata):
            lane.name = saved['name']
            lane.kind = saved['kind']
            lane.marker_mw = list(saved.get('marker_mw', []))
            lane.marker_series = list(saved.get('marker_series', []))
            lane.manual_bands = [tuple(pair) for pair in saved.get('manual_bands', [])]
            lane.excluded_peaks = list(saved.get('excluded_peaks', []))
            lane.bsa_amount = saved.get('bsa_amount', 0)
            lane.bsa_concentration = saved.get('bsa_concentration')
            lane.bsa_load = saved.get('bsa_load')
            lane.quant_load = saved.get('quant_load')
            lane.quant_dilution = saved.get('quant_dilution')
            lane.quant_group = saved.get('quant_group', '')
        self.gel.set_lanes(self.lanes)
        self._compute_mw()
        self._refresh_results()
        self._rebuild_lane_table()
        self._commit_lanes(synced=True)
        self.status.showMessage(tr("status_auto_lane_done", n=len(spans)))
        # Band extraction follows naming/type assignment in stage three.
        self._mark_analysis_stale()

    @staticmethod
    def _split_lanes_by_count(sm, n_target, W):
        """Apply the same width and overlap limits to every detection path."""
        spans = LanesMixin._candidate_lane_spans(sm, n_target, W)
        if spans is None:
            return None
        minimum = max(1, int(np.ceil(W / n_target * .70)))
        maximum = max(minimum, int(np.floor(W / n_target * 1.30)))
        if (not valid_lane_spans(spans, W, count=n_target, contiguous=True)
                or any(not minimum <= b - a + 1 <= maximum for a, b in spans)):
            spans = LanesMixin._global_lane_partition(sm, n_target, W)
        if not valid_lane_spans(spans, W, count=n_target, contiguous=True):
            return None
        if any(not minimum <= b - a + 1 <= maximum for a, b in spans):
            return None
        return spans

    @staticmethod
    def _candidate_lane_spans(sm, n_target, W):
        """뚜렷한 중심이 N개 있으면 인접 중심 사이의 저신호 구간으로 나눈다.
        중심이 불확실하면 균등 경계 주변 ±25%에서 낮은 신호 구간의 중앙을 찾되
        실제 이동은 ±15%로 제한하고,
        간격 사전값을 함께 고려한다. 신호 차이가 없으면 균등 경계를 유지한다.

        예전에는 ±40% 범위에서 무조건 가장 약한 지점으로 스냅했는데, 그
        범위가 넓다 보니 사실상 항상 뭔가에는 끌려가버려 레인 폭이
        지그재그로 들쭉날쭉해지는 문제가 있었다(실제 젤 사진으로 확인함).
        "뚜렷한 근거가 있을 때만 소폭 보정, 없으면 등분선 그대로"로 바꿔
        균등함을 기본값으로 두었다.

        완벽한 자동 분리보다 '항상 정확히 N개가 나오는 안정성'을 우선한다
        — 경계는 레인 모드에서 바로 드래그해 다듬을 수 있다."""
        if len(sm) != W or W < 2 * n_target or n_target <= 0 or not np.all(np.isfinite(sm)) or sm.max() <= 0:
            return None
        seg_w = W / n_target
        # Use observed lane centres when all lanes have broad, distinct evidence.
        # Unlike independent snaps around an equal grid, this tolerates cumulative
        # spacing drift. Ambiguous/missing peaks retain the conservative fallback.
        from scipy.ndimage import gaussian_filter1d
        from scipy.signal import find_peaks
        smooth = gaussian_filter1d(np.asarray(sm, dtype=float), max(1, seg_w * .06))
        amplitude = float(np.ptp(smooth))
        if amplitude > max(.001, float(smooth.max()) * .08):
            peaks, props = find_peaks(smooth, prominence=amplitude * .12,
                                      width=max(2, seg_w * .15),
                                      distance=max(1, int(seg_w * .45)))
            # Missing peaks can reflect merged bands, not empty lanes. Optimize
            # all boundaries together instead of inserting guessed centres into
            # the largest gap (which can split a genuine wide lane).
            if max(3, n_target - max(1, n_target // 5)) <= len(peaks) < n_target:
                # Reserve missing slots only in clearly oversized internal
                # gaps; a merely wider normal gap is not an empty lane.
                spacing = float(np.median(np.diff(peaks)))
                gaps = np.diff(peaks)
                missing = np.where(gaps >= spacing * 1.75,
                                   np.maximum(0, np.rint(gaps / spacing).astype(int) - 1), 0)
                centres = None
                if spacing >= seg_w * .55 and int(missing.sum()) == n_target - len(peaks):
                    centres = [int(peaks[0])]
                    for left, right, amount in zip(peaks, peaks[1:], missing):
                        centres.extend(left + (right - left) * j / (amount + 1)
                                       for j in range(1, amount + 1))
                        centres.append(int(right))
                return LanesMixin._global_lane_partition(smooth, n_target, W, centres)
            if (len(peaks) == n_target
                    and peaks[0] < seg_w and peaks[-1] > W - seg_w
                    and np.all(np.diff(peaks) >= seg_w * .5)
                    and np.all(np.diff(peaks) <= seg_w * 1.6)):
                bounds = [0]
                for left, right in zip(peaks, peaks[1:]):
                    lo = int(left + (right - left) * .2)
                    hi = int(right - (right - left) * .2) + 1
                    local = smooth[lo:hi]
                    floor = float(local.min())
                    shoulder = min(smooth[left], smooth[right])
                    low = np.flatnonzero(local <= floor + max(0., shoulder - floor) * .12)
                    groups = np.split(low, np.flatnonzero(np.diff(low) > 1) + 1)
                    gap = min(groups, key=lambda g: abs(lo + (g[0] + g[-1]) / 2
                                                       - (left + right) / 2))
                    bounds.append(lo + int(round((gap[0] + gap[-1]) / 2)))
                bounds.append(W)
                spans = [(a, b - 1) for a, b in zip(bounds, bounds[1:])]
                if any(not np.ceil(seg_w * .7) <= b - a + 1 <= np.floor(seg_w * 1.3)
                       for a, b in spans):
                    return LanesMixin._global_lane_partition(smooth, n_target, W, peaks)
                return spans
        snap_r = max(1, int(seg_w * 0.25))
        move_r = max(1, int(seg_w * 0.15))
        bounds = [0]
        for i in range(1, n_target):
            center = min(max(int(round(i * seg_w)), 0), W - 1)
            lo = max(0, center - snap_r); hi = min(W, center + snap_r + 1)
            lo = max(lo, bounds[-1] + 1)
            if hi <= lo:
                bounds.append(center)
                continue
            local = sm[lo:hi]
            # Prefer the middle of a low-signal gap, not its first pixel.
            # A soft spacing prior prevents noise from moving a flat boundary.
            floor = float(np.min(local))
            shoulder = float(np.max(sm[max(0, center - int(seg_w * .5)):
                                       min(W, center + int(seg_w * .5) + 1)]))
            contrast = shoulder - floor
            if contrast <= max(.001, shoulder * .08):
                bounds.append(center)
                continue
            low = local <= floor + contrast * .12
            indices = np.flatnonzero(low)
            groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
            candidates = [lo + int(round((g[0] + g[-1]) / 2)) for g in groups if len(g)]
            valley = min(candidates, key=lambda x:
                         (sm[x] - floor) / contrast + .2 * ((x - center) / snap_r) ** 2)
            # Do not snap merely because a local minimum exists: require a
            # meaningful improvement over the equal-spacing boundary itself.
            same_gap = any(len(g) >= 3 and lo + g[0] <= center <= lo + g[-1]
                           and lo + g[0] <= valley <= lo + g[-1] for g in groups)
            boundary = valley if same_gap or sm[center] - sm[valley] >= contrast * .10 else center
            bounds.append(int(np.clip(boundary, center - move_r, center + move_r)))
        bounds.append(W)
        # 경계가 역전되거나 겹치지 않도록 단조 증가 보정
        for i in range(1, len(bounds)):
            if bounds[i] <= bounds[i - 1]:
                bounds[i] = bounds[i - 1] + 1
        bounds[-1] = max(bounds[-1], W)
        spans = [(bounds[i], min(bounds[i + 1], W) - 1) for i in range(len(bounds) - 1)]
        return spans

    @staticmethod
    def _global_lane_partition(signal, count, width, centres=None):
        """Bounded-resolution DP: weak boundary evidence plus a soft width prior."""
        return global_lane_partition(signal, count, width, centres)

    def _clear_lanes(self, *, rebuild=True):
        """레인 목록을 비우는 저수준 동작 — 기하변환으로 좌표가 무효화될
        때나 새 이미지를 시작할 때도 내부적으로 쓰이므로, 여기서는 되돌리기
        기록을 남기지 않는다(그런 자동 초기화까지 별도 단계로 쌓이면 안
        됨 — _replay_history의 _GEOMETRY_OPS 리셋 규칙이 이미 같은 효과를
        재현한다). 사용자가 직접 누르는 '레인 전체 삭제' 버튼은
        _on_clear_lanes_clicked가 처리한다."""
        self._quant_candidates.clear()
        self.lanes = []
        if hasattr(self, 'marker_preset_combo') and self.marker_preset_combo.currentData() is not None:
            self._prepared_marker_pending = True
        self.gel.selected_band = None
        self.gel.set_lanes([])
        self.profile.set_lanes([])
        self.result_table.setRowCount(0)
        self._analysis_stale = False
        if rebuild:
            self._update_analysis_notice()
            self._rebuild_lane_table()

    def _on_clear_lanes_clicked(self):
        self._clear_lanes()
        self._commit_lanes()
        self.status.showMessage(tr("status_lanes_cleared"))

    def _rebuild_lane_table(self):
        """레인 목록을 통째로 다시 그린다 — 이름 변경 하나만 해도 매번
        이 함수가 불려서(_commit_lanes -> _apply_lanes_snapshot), 스크롤
        위치를 미리 저장해뒀다가 되돌리지 않으면 레인이 많을 때 편집할
        때마다 맨 위로 튕겨서 매우 불편했다(실사용 중 보고됨)."""
        self.lane_width_slider.setEnabled(bool(self.lanes))
        self.btn_marker_grid.setVisible(len(self.lanes) >= 2 and
                                        any(l.kind == 'marker' for l in self.lanes))
        scroll_pos = self.lane_table.verticalScrollBar().value()
        selected_row = self.lane_table.currentRow()
        self.lane_table.blockSignals(True)
        self.lane_table.setRowCount(len(self.lanes))
        for row, lane in enumerate(self.lanes):
            r = row
            combo = self.lane_table.cellWidget(r, 1)
            if combo is not None:
                item = self.lane_table.item(r, 0)
                item.setText(lane.name)
                item.setToolTip(lane.name)
                item.setForeground(lane.color)
                combo.setCurrentIndex(LANE_KINDS.index(lane.kind))
                order = self.lane_table.cellWidget(r, 2)
                order.layout().itemAt(1).widget().setEnabled(row < len(self.lanes) - 1)
                continue
            item = QTableWidgetItem(lane.name); item.setForeground(lane.color)
            item.setToolTip(lane.name)
            self.lane_table.setItem(r, 0, item)
            combo = LaneKindCombo(); combo.addItems([tr('lane_kind_' + kind) for kind in LANE_KINDS])
            combo.setStyleSheet(self._combo_css() + 'QComboBox{padding:2px 4px;padding-right:24px;combobox-popup:0;}'
                               'QComboBox QAbstractItemView{padding:0px;}'
                               'QComboBox QAbstractItemView::item{padding:4px 6px;}')
            combo.setCurrentIndex(LANE_KINDS.index(lane.kind))
            # activated는 currentIndexChanged와 달리 '같은 항목을 다시 선택'해도
            # 신호가 발생한다 — 그래야 이미 '마커'인 상태에서 마커를 다시 눌렀을 때
            # MW 입력창을 재오픈할 수 있다(별도 MW 버튼을 없앤 대신 이 방식을 씀).
            combo.activated.connect(lambda idx, i=row, c=combo: self._set_lane_kind(self.lanes[i], idx, c))
            self.lane_table.setCellWidget(r, 1, combo)
            order = QWidget(); oh = QHBoxLayout(order); oh.setContentsMargins(0, 0, 0, 0); oh.setSpacing(2)
            up = QPushButton("↑"); up.setFixedWidth(28); up.setFixedHeight(28); up.setStyleSheet(self._compact_btn_css())
            up.setToolTip(tr("lane_move_up")); up.setAccessibleName(tr("lane_move_up"))
            up.setEnabled(row > 0); up.clicked.connect(lambda _, i=row: self._move_lane(i, -1))
            down = QPushButton("↓"); down.setFixedWidth(28); down.setFixedHeight(28); down.setStyleSheet(self._compact_btn_css())
            down.setToolTip(tr("lane_move_down")); down.setAccessibleName(tr("lane_move_down"))
            down.setEnabled(row < len(self.lanes) - 1); down.clicked.connect(lambda _, i=row: self._move_lane(i, 1))
            delbtn = QPushButton("×"); delbtn.setFixedWidth(28); delbtn.setFixedHeight(28); delbtn.setStyleSheet(self._danger_btn_css(compact=True))
            delbtn.setAccessibleName(tr("delete_this_lane_tip"))
            delbtn.setToolTip(tr("delete_this_lane_tip"))
            delbtn.clicked.connect(lambda _, i=row: self._delete_lane(i))
            oh.addWidget(up); oh.addWidget(down); oh.addWidget(delbtn)
            self.lane_table.setCellWidget(r, 2, order)
            combo.ensurePolished(); order.ensurePolished()
            # Cell widgets need their own font/style-aware height; a fixed 32px
            # row can clip the combo or name editor with larger Windows fonts.
            self.lane_table.setRowHeight(r, max(32,
                self.lane_table.fontMetrics().height() + 12,
                combo.sizeHint().height() + 2, order.minimumSizeHint().height() + 4))
        if 0 <= selected_row < len(self.lanes):
            self.lane_table.setCurrentCell(selected_row, 0)
            self.gel.selected_lane = self.lanes[selected_row]
        self.lane_table.blockSignals(False)
        self.lane_table.verticalScrollBar().setValue(scroll_pos)
        self._update_marker_controls()

    def _renumber_lanes(self):
        """레인 목록 순서를 기준으로 idx(번호·색상)를 다시 매긴다.
        사용자가 직접 이름을 바꾼 레인("Lane N" 기본 이름이 아닌 것)은 이름을 보존한다."""
        for i, lane in enumerate(self.lanes):
            lane.idx = i
            lane.name = lane.name if not lane.name.startswith("Lane ") else f"Lane {i + 1}"

    def _move_lane(self, idx, delta):
        """레인 표시/번호 순서를 위(-1)/아래(+1)로 한 칸 옮긴다.
        레인의 이미지상 위치(x1/x2)는 그대로 두고, 목록 순서·번호(색상 포함)만 바꾼다."""
        j = idx + delta
        if j < 0 or j >= len(self.lanes):
            return
        self.lanes[idx], self.lanes[j] = self.lanes[j], self.lanes[idx]
        self._renumber_lanes()
        self._commit_lanes()
        self.status.showMessage(tr("status_lane_reordered"))

    def _delete_lane(self, idx):
        """레인 하나만 삭제하고, 남은 레인 번호를 1,2,3...으로 재정렬한다."""
        if idx < 0 or idx >= len(self.lanes):
            return
        name = self.lanes[idx].name
        del self.lanes[idx]
        self._renumber_lanes()
        self._commit_lanes()
        self.status.showMessage(tr("status_lane_deleted", name=name, n=len(self.lanes)))

    def _on_lane_renamed(self, row, col):
        if col == 0 and row < len(self.lanes):
            it = self.lane_table.item(row, 0)
            if it:
                self.lanes[row].name = it.text(); self.gel.update()
                self._commit_lanes()

    def _rename_lane_from_preview(self, lane):
        if lane not in self.lanes: return
        row = self.lanes.index(lane)
        self._select_ribbon_tool('lane_list')
        if self._active_tool != 'lane_list': return
        QTimer.singleShot(0, lambda: self._edit_next_lane_name(row))

    def _edit_next_lane_name(self, row):
        if 0 <= row < self.lane_table.rowCount():
            item = self.lane_table.item(row, 0)
            self.lane_table.setCurrentCell(row, 0)
            self.lane_table.scrollToItem(item)
            self.lane_table.editItem(item)
            editor = self.lane_table.focusWidget()
            if isinstance(editor, QLineEdit):
                editor.selectAll()

    def _on_lane_table_selected(self, row, *_):
        self.gel.selected_lane = self.lanes[row] if 0 <= row < len(self.lanes) else None
        self.gel.update()
        self._update_workflow_state()

    def _on_gel_lane_selected(self, lane):
        if lane in self.lanes:
            row = self.lanes.index(lane)
            self.lane_table.setCurrentCell(row, 0)
            self.lane_table.scrollToItem(self.lane_table.item(row, 0))
            if getattr(self, '_active_tool', None) == 'results':
                if self.result_lane_tabs.currentIndex() > 0:
                    self._set_result_lane_tab(lane)
                table = self.result_table
                table.blockSignals(True)
                try:
                    table.clearSelection()
                    table.setCurrentCell(-1, -1)
                    for result_row in range(table.rowCount()):
                        item = table.item(result_row, 0)
                        if item is not None and item.data(Qt.UserRole)[0] is lane:
                            table.setCurrentCell(result_row, 0)
                            table.selectRow(result_row)
                            table.scrollToItem(item)
                            break
                finally:
                    table.blockSignals(False)
                self.gel.selected_band = None
                self.profile.set_quant_band(None)
                self.gel.update()
            if getattr(self, '_active_tool', None) == 'marker':
                self._update_marker_controls()
            self._update_workflow_state()

    def _mark_analysis_stale(self):
        if self.lanes:
            self._quant_candidates.clear()
            self._analysis_stale = True
            self.status.showMessage(tr('analysis_stale'))
            self._compute_std()
            self._update_analysis_notice()
            self._on_marker_lane_changed(self.marker_lane_combo.currentIndex(), refreshing=True)

    def _update_analysis_notice(self):
        if not hasattr(self, "analysis_notice"):
            return
        if not self.lanes:
            self._analysis_stale = False
        count = self.result_table.rowCount()
        if getattr(self, "_analysis_stale", False):
            key = 'analysis_stale'
        elif count:
            key = 'analysis_ready'
        elif any(lane.profile is not None for lane in self.lanes):
            key = 'analysis_no_bands'
        else:
            key = 'analysis_empty'
        self.analysis_notice.setText(tr(key, n=count))
        # Successful detection is reported only in the bottom status bar.
        # Keep actionable empty/stale warnings in the results pane.
        self.analysis_notice.setVisible(key != 'analysis_ready')
        self._update_workflow_state()

    def _set_lane_kind(self, lane, idx, combo):
        if not 0 <= idx < len(LANE_KINDS): return
        new_kind = LANE_KINDS[idx]
        if new_kind == 'marker':
            combo.setCurrentIndex(LANE_KINDS.index(lane.kind))
            self._open_marker_editor(lane)
            return
        elif lane.kind == 'marker' and self.sp_marker_lane.value() == self.lanes.index(lane) + 1:
            self._prepared_marker_pending = False
        lane.kind = new_kind
        self._compute_mw()
        self._refresh_results()
        self._commit_lanes()
        self.gel.update()
        if new_kind in ('marker', 'bsa'):
            self.status.showMessage(tr(new_kind + '_kind_hint'), 8000)

    def _open_marker_editor(self, lane, preset=None):
        if lane not in self.lanes:
            return
        self._cancel_band_tool()
        self._close_marker_editor()
        self.gel.selected_lane = lane
        editor = MarkerEditor(self, lane, load_marker_presets(), preset)
        self.gel.marker_editor = editor
        self.lane_settings_scroll.hide()
        self.lane_table.hide()
        self.lane_panel_layout.addWidget(editor, 1)
        editor.show()
        self.gel.update()

    def _close_marker_editor(self):
        editor = getattr(self.gel, 'marker_editor', None)
        if editor is None:
            return
        self.gel.removeEventFilter(editor)
        self.gel.marker_editor = None
        self.lane_panel_layout.removeWidget(editor)
        editor.hide()
        editor.deleteLater()
        self.lane_settings_scroll.show()
        self.lane_table.setVisible(self._active_tool == 'lane_list')
        self.gel.update()

    def _apply_marker_editor(self, lane, values, series=None):
        self._close_marker_editor()
        if lane not in self.lanes:
            return
        lane.kind = 'marker'
        lane.marker_mw = list(values)
        lane.marker_series = list(series or values)
        self.sp_marker_lane.blockSignals(True)
        self.sp_marker_lane.setValue(self.lanes.index(lane)+1)
        self.sp_marker_lane.blockSignals(False)
        self._prepared_marker_pending = False
        self._commit_lanes()
        self._update_marker_review()
        self.gel.update()

    def _open_marker_presets(self):
        """밴드 분석 여부와 무관하게, 레인 탭에서 바로 마커 프리셋을 추가/삭제."""
        presets = load_marker_presets()
        dlg = MarkerPresetManager(presets, self)
        if dlg.exec_():
            save_marker_presets(dlg.presets)
            self._update_marker_presets()
            self.status.showMessage(tr("status_presets_saved", n=len(dlg.presets)))

    def _on_band_style_changed(self, idx):
        """밴드를 '영역'(경계 박스) 또는 '선'(피크 위치 한 줄)으로 어떻게
        그릴지 바꾼다. 정량값(peak_area/peak_volume)에는 전혀 영향이 없는
        순수 표시 옵션 — combo의 0번이 영역, 1번이 선(아래 STRINGS의
        band_style_area/band_style_line 순서와 일치해야 함)."""
        self._band_display_style = "area" if idx == 0 else "line"
        self.gel.band_display_style = self._band_display_style
        self.gel.update()  # 화면 캔버스 즉시 다시 그리기 (분석을 다시 돌릴 필요 없음)
        self._commit_document_state()

    def run_analysis(self, *, edited_lane=None):
        self._cancel_band_tool()
        self._close_marker_editor()
        if self._gray_orig is None:
            self._info(tr("no_image_title"), tr("no_image_msg")); return
        if not self.lanes:
            self._info(tr("no_lanes_title"), tr("no_lanes_msg")); return
        if not valid_lane_spans([(lane.x1, lane.x2) for lane in self.lanes], self._gray_orig.shape[1]):
            self._info(tr('detect_fail_title'), tr('analysis_invalid_lane_spans'))
            return False
        self._quant_candidates.clear()
        # UI의 '민감도'는 값이 클수록 더 약한 밴드까지 잡히도록 직관적으로 보이게
        # 했고, 실제 find_peaks가 쓰는 prominence는 반대(값이 작을수록 더 잘 잡힘)
        # 라서 여기서 뒤집어 변환한다.
        prom = band_prominence(self.sp_prom.value())
        dist = self.sp_dist.value()
        thresh = self.sl_band_thresh.value()
        smear_max_px = self.sp_smear.value()
        baseline = self.peak_integral_method.currentData()
        integration = self._peak_area_settings()
        if integration.method in FIT_METHODS and 0 < integration.max_width <= integration.min_width:
            self.status.showMessage(tr('peak_fit_invalid_width'))
            return False
        y_top, y_bot = self.gel.vrange if self.gel.vrange else (None, None)
        from .quantitation import SourceQuantitation, PIXEL_OPS
        operations = self._quant_prefix + self._edit_ops[:self._edit_pos+1]
        transformed = self._quant_source is not None and any(name in PIXEL_OPS - {'invert_colors'} for name, _ in operations)
        settings = (prom, dist, thresh, y_top, y_bot, smear_max_px, baseline, integration,
                    self.chk_spots.isChecked(), self._quant_uv,
                    repr([(name, args) for name, args in operations if name in PIXEL_OPS]))
        partial = edited_lane is not None or any(l.peaks is None for l in self.lanes)
        measured = []
        previous = {}
        for lane in self.lanes:
            key = ((lane.x1, lane.x2), settings, tuple(lane.manual_bands), tuple(lane.excluded_peaks))
            if partial and lane is not edited_lane and lane.peaks is not None and lane.analysis_key == key:
                continue
            if (transformed and lane is edited_lane and lane.analysis_key is not None
                    and lane.analysis_key[:2] == key[:2] and lane.quant_traces is not None
                    and getattr(lane, '_measured_source', lambda: None)() is self._quant_source):
                previous[lane] = {
                    (int(t), int(b), int(peak)): (area, volume, trace)
                    for (t, b), peak, area, volume, trace in zip(
                        lane.peak_bounds, lane.peaks, lane.peak_area, lane.peak_volume, lane.quant_traces)
                }
            lane.analyze(self._gray_orig, prom, dist, threshold_pct=thresh,
                         y_top=y_top, y_bot=y_bot, smear_max_px=smear_max_px, baseline=baseline,
                         suppress_spots=self.chk_spots.isChecked(), integration=None if transformed else integration)
            lane.analysis_key = key
            measured.append(lane)
        source = self._quant_source if self._quant_source is not None else self._gray_orig
        if transformed:
            import weakref
            # Keep only the current transform, never an extra image after closing.
            transform_key = settings[-2:]
            if (getattr(self, '_source_transform_key', None) != transform_key
                    or self._source_transform_ref() is not source):
                self._source_transform = SourceQuantitation(weakref.proxy(source), operations, not self._quant_uv)
                self._source_transform_ref = weakref.ref(source)
                self._source_transform_key = transform_key
            self._source_transform.apply(measured, raw=True, baseline=baseline,
                                         integration=integration, previous=previous)
            for lane in measured:
                lane._measured_source = self._source_transform_ref
        if not transformed:
            for lane in measured:
                if lane.peak_bounds is not None:
                    lane.peak_volume = np.array([source[int(t):int(b)+1, lane.x1:lane.x2+1].sum(dtype=np.float64)
                                                 for t,b in lane.peak_bounds])
        marker_changed = self._apply_prepared_marker()
        self.gel.selected_band = None  # 재분석하면 밴드 구성이 바뀔 수 있어 이전 강조는 무효화
        self.gel.set_lanes(self.lanes)
        self.profile.set_lanes(self.lanes)
        self._compute_mw()
        self._analysis_stale = False
        self._refresh_results()
        self._on_marker_lane_changed(self.marker_lane_combo.currentIndex(), refreshing=True)
        total = sum(len(l.peaks) for l in self.lanes if l.kind != 'hidden' and l.peaks is not None)
        n_smear = sum(getattr(l, "n_smear", 0) for l in self.lanes if l.kind != 'hidden')
        if n_smear > 0:
            self.status.showMessage(tr("status_analysis_done_smear", n=total, s=n_smear))
        else:
            self.status.showMessage(tr("status_analysis_done", n=total))
        if integration.method in FIT_METHODS:
            failed = sum(int(np.count_nonzero(~np.isfinite(l.peak_area))) for l in self.lanes
                         if l.kind != 'hidden' and l.peak_area is not None)
            if failed: self.status.showMessage(self.status.currentMessage() + ' · ' + tr('peak_fits_failed', n=failed))
        mismatched = [l.name for l in self.lanes if l.kind == 'marker'
                      and len(l.marker_mw) != len(l.peaks)]
        if mismatched:
            self.status.showMessage(tr('marker_mismatch_names', names=', '.join(mismatched)))
        self.gel.animate_detection_refresh()
        if marker_changed: self._commit_lanes()
        return True

    def _on_mw_extrapolate(self, enabled):
        if getattr(self, '_history_suspended', False): return
        self._compute_mw(); self._refresh_results()
        self._commit_document_state()

    def _compute_mw(self):
        # Never retain a previous calibration when its marker was removed or
        # now has too few valid points (including undo/redo of marker settings).
        def invalidate():
            for lane in self.lanes:
                lane.mw = []
                lane._mw_key = None
            return False
        self.mw_r2_label.setText(tr('mw_regression_placeholder'))
        markers = [l for l in self.lanes if l.kind == "marker"
                   and l.peaks is not None and len(l.peaks) > 0 and len(l.peaks) == len(l.marker_mw) >= 2]
        if not markers or self._gray_orig is None:
            return invalidate()
        H = self._gray_orig.shape[0]
        rf, logmw = [], []
        for lane in markers:
            n = min(len(lane.peaks), len(lane.marker_mw))
            for i in range(n):
                if lane.marker_mw[i] > 0:
                    rf.append(lane.mw_reference_y(i) / H); logmw.append(np.log10(lane.marker_mw[i]))
        if len(rf) < 2:
            return invalidate()

        # rf 기준으로 정렬하고, 같은 rf가 중복되면(마커 레인이 여러 개라 위치가
        # 겹치는 경우) 평균을 내어 PCHIP에 필요한 '엄격히 증가하는 x'를 만든다.
        rf_arr = np.array(rf); logmw_arr = np.array(logmw)
        order = np.argsort(rf_arr)
        rf_sorted = rf_arr[order]; logmw_sorted = logmw_arr[order]
        rf_uniq, logmw_uniq = [], []
        for x, y in zip(rf_sorted, logmw_sorted):
            if rf_uniq and x - rf_uniq[-1] < 1e-9:
                logmw_uniq[-1] = (logmw_uniq[-1] + y) / 2
            else:
                rf_uniq.append(x); logmw_uniq.append(y)

        if len(rf_uniq) < 2:
            return invalidate()

        # 마커 3점 이상이면 PCHIP(곡선이되 단조성 보장, 마커 점을 정확히
        # 통과)을 쓴다 — 선형회귀처럼 전체에 직선 하나를 욱여넣지 않아
        # 마커 사이에서 MW 순서가 뒤집히는 현상이 없다.
        from scipy.interpolate import PchipInterpolator
        from scipy.stats import linregress
        calibration = (tuple(rf_uniq), tuple(logmw_uniq))
        rf_min, rf_max = rf_uniq[0], rf_uniq[-1]

        # R²는 기존처럼 '선형 회귀했다면 얼마나 잘 맞았을까'를 참고 지표로만 보여준다
        # (PCHIP 자체는 점들을 정확히 통과하므로 그 자체의 R²는 항상 1이라 의미가 없다)
        if getattr(self, '_mw_calibration', None) != calibration:
            pchip = PchipInterpolator(rf_uniq, logmw_uniq, extrapolate=True)
            self._mw_model = (pchip, linregress(rf_uniq, logmw_uniq).rvalue ** 2)
            self._mw_calibration = calibration
        pchip, r2 = self._mw_model

        for lane in self.lanes:
            if lane.peaks is None or lane.kind == "marker":
                lane.mw = []
                lane._mw_key = None
            if lane.peaks is None: continue
            if lane.kind == "marker":
                # 마커는 사용자가 입력한 절대값이 정답이므로 보간/회귀로 덮어쓰지 않는다.
                if len(lane.peaks) != len(lane.marker_mw): continue
                n = min(len(lane.peaks), len(lane.marker_mw))
                lane.mw = [lane.marker_mw[i] if lane.marker_mw[i] > 0 else None for i in range(n)]
                lane.mw += [None] * (len(lane.peaks) - n)
            else:
                positions = tuple(lane.mw_reference_y(i) / H for i in range(len(lane.peaks)))
                key = (calibration, self.chk_mw_extrapolate.isChecked(), positions)
                if getattr(lane, '_mw_key', None) == key and len(lane.mw) == len(positions):
                    continue
                mw_list = []
                for x in positions:
                    # Outside the calibration range, omit by default; never
                    # present a clamped endpoint as a measured MW.
                    if x < rf_min or x > rf_max:
                        if not self.chk_mw_extrapolate.isChecked():
                            mw_list.append(None)
                            continue
                        # Continue the nearest terminal log(MW) slope rather
                        # than extrapolating a cubic that can turn back up.
                        i, j = (0, 1) if x < rf_min else (-2, -1)
                        value = logmw_uniq[i] + (x-rf_uniq[i]) * (logmw_uniq[j]-logmw_uniq[i]) / (rf_uniq[j]-rf_uniq[i])
                    else:
                        value = float(pchip(x))
                    mw_list.append(round(10 ** value, 1) if np.isfinite(value) and -3 <= value <= 9 else None)
                lane.mw = mw_list
                lane._mw_key = key
        self.gel.update()
        self.mw_r2_label.setText(tr("mw_interp_result", r2=r2, n_markers=len(markers), n_points=len(rf_uniq)))
        self.status.showMessage(tr("status_mw_interp_done", r2=r2, n_markers=len(markers)))
        return True

    def _compute_std(self):
        metric = self.quant_method.currentText()
        if self.quant_method.currentData() == 'peak_area':
            metric += ' · ' + self.peak_area_method.currentText() + ' · ' + self.peak_integral_method.currentText()
        self.std_view.metric_label = metric

        def _reset_result(message, single_bsa_count=0):
            self.std_view.clear()
            self.std_view.hide()
            self.std_label.setStyleSheet(f"color:{MUTE};font-size:11px;")
            self.std_label.setText(message)
            self._fit_result_scroll()
            if single_bsa_count > 0:
                self.quant_confirm_single_bsa.setText(tr('quant_confirm_single_bsa', count=single_bsa_count))
                self.quant_confirm_single_bsa.show()
            else:
                self.quant_confirm_single_bsa.hide()
            self.quant_copy_result.setEnabled(False)
            self._refresh_quant_review(None)

        if getattr(self, '_analysis_stale', False):
            _reset_result(tr('workflow_stale_hint'))
            return
        if self._quant_candidates:
            _reset_result(tr('quant_review_pending'))
            return
        bsa = [lane for lane in self.lanes if lane.kind == "bsa"]
        pending = [lane.name for lane in bsa if self._bsa_pending(lane)]
        if pending:
            _reset_result(tr('quant_bsa_pending', lanes=', '.join(pending)))
            return
        vols = [self._selected_volume(lane) for lane in bsa]
        missing = [lane.name for lane, value in zip(bsa, vols) if value is None]
        if missing:
            single_bsa = sum(1 for lane, value in zip(bsa, vols)
                             if value is None and lane.peaks is not None and len(lane.peaks) == 1)
            _reset_result(tr('quant_missing_standard', lanes=', '.join(missing)), single_bsa_count=single_bsa)
            return
        if len(bsa) < 2:
            _reset_result(tr("std_need_more_lanes"))
            return
        amounts = [l.bsa_amount for l in bsa]
        if (not np.all(np.isfinite(vols)) or not np.all(np.isfinite(amounts))
                or min(amounts) < 0 or np.ptp(vols) <= 0 or np.ptp(amounts) <= 0):
            _reset_result(tr('quant_invalid_standards'))
            return
        from scipy.stats import linregress
        # Fit measured signal against known loaded mass, then invert for samples.
        response, baseline, r, _, _ = linregress(amounts, vols)
        # RawIntDen sums native brightness; darker bands may have less signal.
        if not np.isfinite(response) or response == 0 or (response < 0 and self.quant_method.currentData() != 'raw'):
            _reset_result(tr('quant_nonpositive'))
            return
        slope, icept = 1 / response, -baseline / response
        r2 = r ** 2
        conc_mode = (all(l.bsa_concentration is not None and l.bsa_load is not None and l.bsa_load > 0 for l in bsa)
                     and len({round(float(l.bsa_load), 6) for l in bsa}) == 1)
        common_load = float(bsa[0].bsa_load) if conc_mode else None
        est_lines = []
        estimates = {}
        sample_points = []
        by_group = {}
        for lane in self.lanes:
            if lane.kind != "sample" or lane.peak_volume is None: continue
            tot = self._selected_volume(lane)
            if tot is None or not np.isfinite(tot):
                est_lines.append(f"{lane.name}: " + tr(self._quant_band_state(lane)))
                continue
            if not min(vols) <= tot <= max(vols):
                est_lines.append(f"{lane.name}: " + tr('quant_outside'))
                estimates[lane] = tr('quant_outside')
                continue
            est = slope * tot + icept
            if not min(amounts) - 1e-10 <= est <= max(amounts) + 1e-10:
                est_lines.append(f"{lane.name}: " + tr('quant_outside'))
                estimates[lane] = tr('quant_outside')
                continue
            sample_points.append((est / common_load if conc_mode else est, tot, lane.name))
            line = tr("std_sample_est_line", name=lane.name, est=est)
            est_cell = f'{est:.2f} μg'
            if (lane.quant_load is not None and lane.quant_dilution is not None
                    and np.isfinite(lane.quant_load) and np.isfinite(lane.quant_dilution)
                    and lane.quant_load > 0 and lane.quant_dilution >= 1):
                conc = est * lane.quant_dilution / lane.quant_load
                line += ' · ' + tr('quant_stock_conc', conc=conc)
                est_cell = f'{conc:.3g} mg/mL\n({est:.2f} μg)'
                if lane.quant_group and conc > 0:
                    by_group.setdefault(lane.quant_group, []).append(conc)
            est_lines.append(line)
            estimates[lane] = est_cell
        if conc_mode:
            x_vals = [float(l.bsa_concentration) for l in bsa]
            fit_slope, fit_icept = response * common_load, baseline
            self.std_view.x_label = tr('std_xaxis_conc')
        else:
            x_vals = amounts
            fit_slope, fit_icept = response, baseline
            self.std_view.x_label = tr('std_xaxis_mass')
        self.std_view.y_label = tr('std_yaxis_signal')
        self.std_view.set_fit(x_vals, vols, fit_slope, fit_icept, r2, samples=sample_points)
        txt = tr("std_curve_summary", metric=metric, r2=r2, slope=slope, icept=icept)
        if conc_mode:
            txt += "\n" + tr('std_curve_conc_line', vol=common_load,
                             slope=slope / common_load, icept=icept / common_load)
        if len(set(amounts)) == 2:
            txt += "\n" + tr('quant_two_levels')
        if est_lines:
            txt += "\n\n" + tr("std_sample_est_header") + "\n" + "\n".join(est_lines)
        for group, concentrations in by_group.items():
            if len(concentrations) >= 2:
                txt += "\n" + tr('quant_dilution_spread', group=group, count=len(concentrations),
                                  low=min(concentrations), high=max(concentrations),
                                  ratio=max(concentrations)/min(concentrations))
        self.std_label.setStyleSheet(f"color:{INKT};font-size:11px;")
        self.std_label.setText(txt)
        self._fit_result_scroll()
        self.quant_confirm_single_bsa.hide()
        self.std_view.show()
        self.quant_copy_result.setEnabled(True)
        self._refresh_quant_review(estimates)

    def _refresh_results(self):
        count = sum(len(l.peaks) for l in self.lanes if l.kind != 'hidden' and l.peaks is not None)
        self.result_table.setRowCount(count)
        tip = tr('result_cell_tip')
        r = -1
        for lane in self.lanes:
            if lane.kind == 'hidden' or lane.peaks is None: continue
            for j in range(len(lane.peaks)):
                r += 1
                mw = f"{lane.mw[j]:.1f}" if j < len(lane.mw) and lane.mw[j] is not None and lane.mw[j] > 0 else "—"
                area = lane.peak_area[j] if lane.peak_area is not None else np.nan
                inten = f"{area:.1f}" if np.isfinite(area) else "—"
                vol = f"{lane.peak_volume[j]:.0f}" if lane.peak_volume is not None else "—"
                values = (lane.name, str(j + 1), mw, inten, vol)
                first = self.result_table.item(r, 0)
                signature = (id(lane), j, values, lane.color.rgba(), tip, lane.peak_area is None)
                if first is not None and getattr(first, '_rendered', None) == signature:
                    continue
                for c, val in enumerate(values):
                    it = self.result_table.item(r, c)
                    if it is None:
                        it = QTableWidgetItem()
                        it.setTextAlignment((Qt.AlignLeft if c == 0 else Qt.AlignRight) | Qt.AlignVCenter)
                        self.result_table.setItem(r, c, it)
                    it.setText(val)
                    it.setForeground(lane.color)
                    it.setData(Qt.UserRole, (lane, j))
                    description = self.result_table.horizontalHeaderItem(c).toolTip()
                    if c == 2 and mw == '—':
                        description = tr('result_mw_missing_tip')
                    if c == 3 and lane.peak_area is not None and not np.isfinite(area):
                        description = tr('peak_fit_failed')
                    it.setToolTip(val + '\n' + description + '\n' + tip)
                self.result_table.item(r, 0)._rendered = signature
        tabs = self.result_lane_tabs
        previous = tabs.tabData(tabs.currentIndex())
        tabs.blockSignals(True)
        while tabs.count() > 1: tabs.removeTab(tabs.count()-1)
        next_tab = 0
        for lane in self.lanes:
            if lane.kind == 'hidden': continue
            i = tabs.addTab(lane.name if len(lane.name) <= 20 else lane.name[:19] + '…')
            tabs.setTabToolTip(i, lane.name)
            tabs.setTabData(i, (lane.x1, lane.x2))
            if tabs.tabData(i) == previous: next_tab = i
        tabs.setCurrentIndex(next_tab)
        tabs.blockSignals(False)
        self._filter_result_rows(next_tab)
        self._compute_std()
        self._update_analysis_notice()

    def _filter_result_rows(self, index):
        table = self.result_table
        key = self.result_lane_tabs.tabData(index)
        table.blockSignals(True)
        table.clearSelection()
        table.setCurrentCell(-1, -1)
        for row in range(table.rowCount()):
            lane, _ = table.item(row, 0).data(Qt.UserRole)
            table.setRowHidden(row, key is not None and (lane.x1, lane.x2) != key)
        table.blockSignals(False)

    def _set_result_lane_tab(self, lane):
        tabs = self.result_lane_tabs
        index = next((i for i in range(1, tabs.count())
                      if tabs.tabData(i) == (lane.x1, lane.x2)), 0)
        tabs.setCurrentIndex(index)

    def _on_result_cell_clicked(self, row, _col):
        """결과 표에서 행을 클릭하면 그 밴드를 캔버스에서 굵게 강조 표시한다 —
        레인이 많을 때 어느 박스가 어느 결과 행인지 한눈에 대응이 안 되던
        문제라, 클릭으로 캔버스 쪽을 짚어주게 했다."""
        it = self.result_table.item(row, 0)
        self.gel.selected_band = it.data(Qt.UserRole) if it else None
        if self.gel.selected_band and getattr(self, '_active_tool', None) == 'results':
            self.gel.selected_lane = self.gel.selected_band[0]
            self._update_workflow_state()
        self.gel.update()

    def _cancel_band_tool(self):
        for button in self.band_tools.values():
            button.setChecked(False)
        self.gel._band_start = None
        self.gel.update()

    def _toggle_band_tool(self, mode, on):
        if on:
            for key, button in self.band_tools.items():
                if key != mode:
                    button.setChecked(False)
        self.gel.band_tool = mode if on else None
        self.gel._band_start = None
        self.gel.update()
        hint = tr({'add':'drag_band', 'move':'drag_move_band', 'exclude':'pick_band'}[mode])
        if on:
            if mode != 'add' and not self.gel.show_overlay:
                self._cancel_band_tool()
                self.status.showMessage(tr('band_needs_overlay'), 4000)
                return
            if mode == 'exclude' and self.gel.selected_band:
                self._exclude_band()
                return
            self.gel.setFocus(Qt.OtherFocusReason)
            self.status.showMessage(hint)
        elif self.status.currentMessage() == hint:
            self.status.clearMessage()

    def _move_band(self, lane, index, delta):
        self._cancel_band_tool()
        if (self._analysis_stale or lane not in self.lanes or lane.peaks is None
                or not lane.peak_bounds or not 0 <= index < len(lane.peak_bounds)):
            return
        old = lane.peak_bounds[index]
        moved = self.gel.moved_bounds(lane, index, delta)
        if moved == old:
            return
        peak = int(lane.peaks[index])
        if old in lane.manual_bands:
            lane.manual_bands.remove(old)
            for y in lane.covered_peaks:
                if old[0] <= y <= old[1] and y not in lane.excluded_peaks:
                    lane.excluded_peaks.append(y)
        elif peak not in lane.excluded_peaks:
            lane.excluded_peaks.append(peak)
        lane.manual_bands.append(moved)
        if lane.quant_peak_y == peak:
            lane.quant_peak_y = sum(moved)//2
        if self.run_analysis(edited_lane=lane):
            self._commit_lanes(synced=True)

    def _add_manual_band(self, lane, top, bottom):
        if self._analysis_stale or lane not in self.lanes or lane.peaks is None: return
        lo, hi = self.gel.vrange or (0, len(lane.profile) - 1)
        if (not lo <= top < bottom <= hi or
                any(a <= bottom and b >= top for a, b in lane.manual_bands)):
            self.status.showMessage(tr('invalid_band'))
            return
        self._cancel_band_tool()
        lane.manual_bands.append((top, bottom))
        self._apply_band_edit(lane)

    def _exclude_band(self):
        self._cancel_band_tool()
        lane, index = self.gel.selected_band or (None, None)
        if (self._analysis_stale or lane not in self.lanes or lane.peaks is None
                or not 0 <= index < len(lane.peaks)):
            self.status.showMessage(tr('pick_band'))
            return
        bounds = lane.peak_bounds[index]
        if bounds in lane.manual_bands:
            lane.manual_bands.remove(bounds)
        y = int(lane.peaks[index])
        if y not in lane.excluded_peaks:
            lane.excluded_peaks.append(y)
        self._apply_band_edit(lane)

    def _apply_band_edit(self, lane):
        # Preserve a confirmed BSA selection when editing an unrelated band.
        y = lane.quant_peak_y
        if y is not None and (y in lane.excluded_peaks or
                              any(a <= y <= b for a, b in lane.manual_bands)):
            lane.quant_peak_y = None
        if self.run_analysis(edited_lane=lane):
            # Analysis already refreshed the overlay, table and quantitation.
            self._commit_lanes(synced=True)

    def _on_gel_band_selected(self, lane, band_index):
        if getattr(self, '_active_tool', None) == 'marker':
            self.gel.selected_lane = lane
            self.gel.selected_band = (lane, band_index)
            self.gel.update()
            return
        if getattr(self, '_active_tool', None) == 'quant':
            self._stage_quant_band(lane, band_index)
            return
        if self.result_lane_tabs.currentIndex() > 0:
            self._set_result_lane_tab(lane)
        for row in range(self.result_table.rowCount()):
            item = self.result_table.item(row, 3)
            if item is not None and item.data(Qt.UserRole) == (lane, band_index):
                self.tabs.setCurrentWidget(self.analysis_tab)
                self.result_table.selectRow(row)
                self.result_table.setCurrentCell(row, 3)
                self.result_table.scrollToItem(item)
                return
