"""Recent documents. Decode only the embedded picture, never the analysis."""
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from threading import Event
from zipfile import ZipFile

from PIL import Image
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, Qt, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)

from .fileio import _load_recent_files, _read_pins, _write_pins
from .i18n import tr
from .imaging import pil_to_pixmap
from .theme import MUTE, INKT, INK1


def _thumbnail(path):
    with ExitStack() as stack:
        member = {'.bandwagon': 'image.png', '.bwcomposite': 'blend.png'}.get(path.suffix.lower())
        if member:
            archive = stack.enter_context(ZipFile(path))
            source = stack.enter_context(archive.open(member))
        else:
            source = path
        image = stack.enter_context(Image.open(source))
        image.thumbnail((480, 232), Image.Resampling.BILINEAR)
        return image.convert('RGB')


class _Signals(QObject):
    ready = pyqtSignal(object, str, str, object)


class _Reader(QRunnable):
    def __init__(self, paths, cancel):
        super().__init__()
        self.paths, self.cancel = paths, cancel
        self.signals = _Signals()

    def run(self):
        for name in self.paths:
            if self.cancel.is_set():
                return
            date, thumb = '', None
            try:
                path = Path(name)
                date = datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d')
                thumb = _thumbnail(path)
            except Exception:
                # A broken thumbnail must not prevent opening the other files.
                pass
            if not self.cancel.is_set():
                self.signals.ready.emit(self.cancel, name, date, thumb)


class StartPage(QScrollArea):
    def __init__(self, window):
        super().__init__()
        self.owner = window
        self.cancel = Event()
        self.cards = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        body = QWidget()
        self.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 16, 24, 16)
        header = QHBoxLayout()
        title = QLabel(tr('menu_recent_files'))
        title.setStyleSheet(f'color:{INKT};font-size:20px;font-weight:600')
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        layout.addLayout(self.grid)
        layout.addStretch()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.cancel.set()
        super().hideEvent(event)

    def refresh(self):
        self.cancel.set()
        if not self.isVisible():
            return
        self.cancel = Event()
        self.cards.clear()
        while self.grid.count():
            item = self.grid.takeAt(0).widget()
            item.hide()
            item.deleteLater()
        pins = _read_pins()
        paths = sorted(_load_recent_files(), key=lambda p: p not in pins)
        if not paths:
            empty = QLabel(tr('workflow_empty_hint'))
            empty.setAlignment(Qt.AlignCenter)
            empty.setMinimumHeight(180)
            self.grid.addWidget(empty, 0, 0, 1, 3)
            return
        for index, name in enumerate(paths):
            card = QPushButton()
            card.setFixedHeight(182)
            card.setMinimumWidth(0)
            card.setStyleSheet(f'QPushButton {{background:{INK1};border:1px solid #505050;'
                               'border-radius:8px;padding:0} QPushButton:hover, QPushButton:focus'
                               '{border:2px solid #60cdff} QLabel {background:transparent;border:none}')
            box = QVBoxLayout(card)
            box.setSpacing(3)
            photo = QLabel()
            photo.setFixedHeight(116)
            photo.setAlignment(Qt.AlignCenter)
            title = QLabel(('★  ' if name in pins else '') + Path(name).name)
            title.setTextFormat(Qt.PlainText)
            detail = QLabel()
            detail.setStyleSheet(f'color:{MUTE}')
            for label in (photo, title, detail):
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
                label.setSizePolicy(label.sizePolicy().Ignored, label.sizePolicy().Preferred)
                box.addWidget(label)
            card.setAccessibleName(title.text())
            card.clicked.connect(lambda _, p=name: self.owner._open_recent_file(p))
            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(
                lambda pos, p=name, c=card: self._menu(p, c.mapToGlobal(pos)))
            self.grid.addWidget(card, index//3, index%3)
            self.grid.setColumnStretch(index%3, 1)
            self.cards[name] = photo, detail
        for col in range(3):
            self.grid.setColumnStretch(col, 1)
        reader = _Reader(paths, self.cancel)
        reader.signals.ready.connect(self._ready, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(reader)

    def _ready(self, cancel, name, date, thumb):
        if cancel.is_set() or cancel is not self.cancel:
            return
        photo, detail = self.cards[name]
        if thumb is not None:
            photo.setPixmap(pil_to_pixmap(thumb).scaled(
                photo.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if not date:
            photo.setText(tr('recent_file_missing_title'))
            photo.parentWidget().setStyleSheet('color:gray;background:transparent')
        detail.setText(Path(name).suffix[1:].upper() + '    ' + date)

    def _menu(self, name, pos):
        pins = _read_pins().intersection(_load_recent_files())
        menu = QMenu(self)
        pin = menu.addAction(tr('recent_unpin' if name in pins else 'recent_pin'))
        folder = menu.addAction(tr('recent_folder'))
        remove = menu.addAction(tr('recent_remove'))
        action = menu.exec_(pos)
        if action is pin:
            _write_pins(pins ^ {name})
            self.refresh()
        elif action is folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(name).parent)))
        elif action is remove:
            self.owner._remove_recent(name)
        menu.deleteLater()
