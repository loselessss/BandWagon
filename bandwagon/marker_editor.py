"""Inline marker alignment; draft assignments never enter analysis or exports."""
import hashlib
import math

from PyQt5.QtCore import Qt, QEvent
from PyQt5.QtGui import QColor, QPen
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel,
                             QLineEdit, QPushButton, QTableWidget, QHeaderView,
                             QSizePolicy, QDoubleSpinBox)
from .imaging import pil_to_pixmap
from .i18n import tr
from .widgets import CleanDoubleSpinBox


def aligned_values(series, count, band, ref):
    start = ref - band
    return [series[i] if 0 <= i < len(series) else 0
            for i in range(start, start + count)]


class MarkerEditor(QWidget):
    def __init__(self, win, lane, presets, preset=None):
        super().__init__()
        self.win, self.lane = win, lane
        self.n = len(lane.peaks) if lane.peaks is not None and not win._analysis_stale else 0
        self.anchor = None
        self.spins = []
        self.loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        title = QLabel(tr('align_title', name=lane.name))
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout.addWidget(title)
        self.preset = QComboBox()
        self.preset.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.preset.addItem(tr('preset_manual_entry'), None)
        for p in presets:
            self.preset.addItem(p['name'], p)
        if preset and preset not in presets:
            self.preset.addItem(preset['name'], preset)
        layout.addWidget(self.preset)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(self.hint)
        if self.n:
            row = QHBoxLayout()
            row.addWidget(QLabel(tr('align_ref')))
            self.reference = QComboBox()
            row.addWidget(self.reference, 1)
            self.color = QComboBox()
            for key, color in [('red','#ff6068'), ('blue','#54bcff'), ('green','#63e3a2')]:
                self.color.addItem(tr('align_'+key), color)
            row.addWidget(self.color)
            layout.addLayout(row)
            self.table = QTableWidget(self.n, 2)
            self.table.setHorizontalHeaderLabels([tr('col_band'), 'kDa'])
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.table.verticalHeader().setDefaultSectionSize(33)
            self.table.setSelectionBehavior(QTableWidget.SelectRows)
            self.table.setSelectionMode(QTableWidget.SingleSelection)
            self.table.setStyleSheet(win._table_css())
            self.table.setMinimumHeight(96)
            layout.addWidget(self.table, 1)
            # Crop from the unretouched lane, not the annotated display.
            for i, peak in enumerate(lane.peaks):
                label = QLabel()
                label.setAlignment(Qt.AlignCenter)
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
                radius = max(4, (lane.x2-lane.x1)//6)
                region = win._orig.crop((lane.x1, max(0,int(peak)-radius), lane.x2+1,
                                         min(win._orig.height,int(peak)+radius+1)))
                label.setPixmap(pil_to_pixmap(region).scaled(86,27,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                self.table.setCellWidget(i, 0, label)
                spin = CleanDoubleSpinBox()
                spin.setRange(0, 1000000)
                spin.setDecimals(2)
                spin.setSpecialValueText('—')
                spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
                spin.setStyleSheet(win._spin_css())
                spin.valueChanged.connect(self.preview)
                self.table.setCellWidget(i,1,spin)
                self.spins.append(spin)
            self.table.cellClicked.connect(lambda i,c: self.align(i) if c == 0 else None)
            self.table.verticalHeader().sectionClicked.connect(self.align)
            self.reference.currentIndexChanged.connect(self.realign)
            self.color.currentIndexChanged.connect(self.preview)
            row = QHBoxLayout()
            for key, fn in [('up',lambda: self.shift(-1)), ('down',lambda: self.shift(1)),
                            ('reset',self.reset_values)]:
                b = QPushButton(tr('align_'+key))
                b.clicked.connect(fn)
                row.addWidget(b)
            layout.addLayout(row)
        else:
            self.sequence = QLineEdit()
            self.sequence.setPlaceholderText('180, 130, 95, 70, 56, …')
            layout.addWidget(self.sequence)
            layout.addStretch()
        row = QHBoxLayout()
        self.apply = QPushButton(tr('align_apply'))
        self.apply.setStyleSheet(win._btn_accent_css())
        self.apply.clicked.connect(self.accept)
        cancel = QPushButton(tr('align_cancel'))
        cancel.clicked.connect(win._close_marker_editor)
        row.addWidget(cancel)
        row.addWidget(self.apply)
        layout.addLayout(row)
        existing = list(lane.marker_mw)
        stored = getattr(lane, 'marker_series', [])
        if stored and not any(p['mw'] == stored for p in presets) and not preset:
            self.preset.addItem(tr('align_saved'), {'name':tr('align_saved'), 'mw':stored})
        for i in range(1,self.preset.count()):
            p = self.preset.itemData(i)
            if p == preset or (not preset and (stored or existing) == p['mw']):
                self.preset.setCurrentIndex(i)
                break
        self.preset.currentIndexChanged.connect(self.reset_values)
        self.reset_values()
        if existing and not preset and (not self.n or len(existing)==self.n):
            self.fill(existing)
            if self.n and self.series and self.reference.currentData() in existing:
                self.anchor = existing.index(self.reference.currentData())
                self.preview()
        win.gel.installEventFilter(self)

    def reset_values(self):
        p = self.preset.currentData()
        self.series = list(p['mw']) if p else []
        self.anchor = None
        if self.n:
            self.loading = True
            self.reference.clear()
            for v in self.series:
                self.reference.addItem(f'{v:g}', v)
            self.reference.setEnabled(bool(p))
            self.color.setEnabled(bool(p))
            if p:
                self.pref_key = 'markerAnchor/' + hashlib.sha256(
                    str((p['name'], self.series)).encode()).hexdigest()
                default = self.series.index(70) if 70 in self.series else 0
                ref = self.win._layout_settings.value(self.pref_key, default, type=int)
                self.reference.setCurrentIndex(ref if 0 <= ref < len(self.series) else default)
                color = self.win._layout_settings.value(self.pref_key+'/color',0,type=int)
                self.color.setCurrentIndex(color if 0 <= color < self.color.count() else 0)
            self.loading = False
        self.hint.setText(tr('align_hint' if self.n and p else
                             'align_manual' if self.n else 'marker_sequence'))
        self.fill(self.series or self.lane.marker_mw)

    def fill(self, values):
        if not self.n:
            self.sequence.setText(', '.join(map(str, values)))
            return
        self.loading = True
        for i, spin in enumerate(self.spins):
            spin.setValue(values[i] if i < len(values) else 0)
        self.loading = False
        self.preview()

    def values(self):
        if self.n:
            return [s.value() for s in self.spins]
        try:
            return [float(v) for v in self.sequence.text().replace(',', ' ').split()]
        except ValueError:
            return []

    def realign(self):
        if not self.loading and self.anchor is not None:
            self.align(self.anchor)

    def align(self, i):
        if not self.series or not 0 <= i < self.n:
            return
        self.anchor = i
        self.table.selectRow(i)
        self.fill(aligned_values(self.series, self.n, i, self.reference.currentIndex()))

    def shift(self, delta):
        if self.anchor is not None:
            self.align(self.anchor+delta)
        else:
            values = self.values()
            self.fill(values[1:]+[0] if delta < 0 else [0]+values[:-1])

    def preview(self):
        if self.loading:
            return
        for i in range(self.n):
            color = self.color.currentData() if i == self.anchor else 'transparent'
            self.table.cellWidget(i,0).setStyleSheet(f'border:2px solid {color};')
        self.win.gel.update()

    def accept(self):
        values = self.values()
        positive = [v for v in values if v > 0]
        if (len(positive)<2 or not all(math.isfinite(v) and 0 <= v <= 1000000 for v in values)
                or any(a <= b for a,b in zip(positive, positive[1:]))):
            self.hint.setText(tr('align_invalid'))
            return
        if self.n and self.series:
            settings = self.win._layout_settings
            settings.setValue(self.pref_key, self.reference.currentIndex())
            settings.setValue(self.pref_key+'/color', self.color.currentIndex())
        self.win._apply_marker_editor(self.lane, values, self.series or values)

    def eventFilter(self, gel, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
            if e.button() == Qt.RightButton:
                return True
            if e.button() == Qt.LeftButton:
                if self.n and e.type() == QEvent.MouseButtonPress:
                    hit = gel._band_hit(e.x(), e.y())
                    if hit and hit[0] is self.lane:
                        self.align(hit[1])
                return True
        return False

    def draw(self, painter, gel):
        if not self.n:
            return
        painter.save()
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        fm = painter.fontMetrics()
        left, right = gel._ix_to_wx(self.lane.x1), gel._ix_to_wx(self.lane.x2)
        for i, value in enumerate(self.values()):
            y = round(gel._iy_to_wy(float(self.lane.peaks[i])))
            is_anchor = (i == self.anchor)
            line_color = QColor(self.color.currentData()) if is_anchor else QColor('#ffffff' if value else '#cbd5e1')
            accent = QColor(self.color.currentData()) if is_anchor else QColor(self.lane.color)
            painter.setPen(QPen(QColor(0, 0, 0, 180 if is_anchor else 150), 5 if is_anchor else 4))
            painter.drawLine(round(left), y, round(right), y)
            painter.setPen(QPen(line_color, 3 if is_anchor else 2,
                                Qt.SolidLine if (is_anchor or value) else Qt.DashLine))
            painter.drawLine(round(left), y, round(right), y)
            text = f'{value:g}' if value else '—'
            width = fm.horizontalAdvance(text) + 10
            if right + width + 4 < gel.width():
                x = round(right + 4)
                tick_a, tick_b = round(right), x
            else:
                x = round(left - width - 4)
                tick_a, tick_b = x + width, round(left)
            painter.setPen(QPen(accent, 1.5 if is_anchor else 1))
            painter.drawLine(tick_a, y, tick_b, y)
            painter.setBrush(QColor(18, 22, 28, 235))
            painter.drawRect(x, y - 9, width, 18)
            painter.setPen(QColor(self.color.currentData()) if is_anchor else QColor('#ffffff' if value else '#9aa4b2'))
            painter.drawText(x, y - 9, width, 18, Qt.AlignCenter, text)
        painter.restore()
