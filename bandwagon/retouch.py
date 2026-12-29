"""Display-only retouching. Never mutate the source or analysis buffers."""
import numpy as np
from PIL import Image
from PyQt5.QtCore import Qt, QEvent, QPointF
from PyQt5.QtGui import QColor, QPen, QPolygonF
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QComboBox, QCheckBox
from .i18n import tr


def _gray(image):
    scale = min(1., 1500 / max(image.size))
    small = image.convert('L').resize(tuple(max(1, round(n*scale)) for n in image.size))
    return np.asarray(small), scale


def bubbles(image, sensitivity=50):
    """Require a curved contour covering multiple sectors, not just a few votes."""
    import cv2
    gray, scale = _gray(image)
    h, w = gray.shape
    smooth = cv2.GaussianBlur(gray, (9, 9), 1.7)
    candidates = []
    for threshold in (40, 12, 7) if sensitivity > 65 else (40, 12):
        edges = cv2.Canny(smooth, threshold*.45, threshold)
        for contour in cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0]:
            if not 24 <= len(contour) <= 1500:
                continue
            _, _, width, height = cv2.boundingRect(contour)
            if min(width, height) < 10 or max(width, height) > 230:
                continue
            (x, y), (a, b), _ = cv2.fitEllipse(contour)
            if not (12 <= a <= b <= min(220, min(w,h)*.36) and a >= .73*b):
                continue
            r = (a+b)/4
            if not (r+2 < x < w-r-2 and r+2 < y < h-r-2):
                continue
            dx, dy = contour[:, 0].T - np.array([[x], [y]])
            error = np.abs(np.hypot(dx, dy)-r)
            good = error <= max(2, r*.14)
            if good.mean() < .78:
                continue
            sectors = ((np.arctan2(dy[good], dx[good])+np.pi)*12/np.pi).astype(int) % 24
            coverage = len(np.unique(sectors))
            if coverage < 18 - sensitivity*.11:
                if r < 25 or coverage < max(7, 12-sensitivity*.1):
                    continue
                # On faint large bubbles only one arc may be visible.
                t = np.arange(48)*np.pi/24
                def sample(f):
                    return gray[np.rint(y+r*f*np.sin(t)).astype(int).clip(0,h-1),
                                np.rint(x+r*f*np.cos(t)).astype(int).clip(0,w-1)].astype(float)
                contrast = sample(.65)-sample(1.2)
                if max((contrast>=2).mean(), (contrast<=-2).mean()) < .65:
                    continue
            # Reject lane edges and specular highlights with dissimilar surroundings.
            theta = np.arange(48)*np.pi/24
            outside = gray[np.rint(y+(r+3)*np.sin(theta)).astype(int).clip(0,h-1),
                           np.rint(x+(r+3)*np.cos(theta)).astype(int).clip(0,w-1)]
            spread = np.percentile(outside, 90)-np.percentile(outside, 10)
            if spread > 12 + sensitivity*.45 or gray[round(y), round(x)] >= 245:
                continue
            candidates.append((coverage-error.mean()/r, round(x/scale), round(y/scale),
                               round(b/2/scale)))
    result = []
    for _, x, y, r in sorted(candidates, reverse=True):
        if all((x-u)**2+(y-v)**2 > max(r,s)**2 for u,v,s in result):
            result.append((x,y,r))
            if len(result) == 60:
                break
    return result


def reflections(image, sensitivity=50):
    """Return bright connected regions with local contrast as source-space polygons."""
    import cv2
    gray, scale = _gray(image)
    h, w = gray.shape
    bright = (gray >= 255 - round(.42*sensitivity)).astype(np.uint8)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((5,5),np.uint8))
    contours = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    found = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(c)
        if area < 24:
            break
        x,y,a,b = cv2.boundingRect(c)
        if area > .06*w*h or min(a,b)<4 or max(a,b)>8*min(a,b) or a*b > .15*w*h:
            continue
        left, top = max(0,x-12), max(0,y-12)
        region = gray[top:y+b+12,left:x+a+12]
        mask = np.zeros_like(region)
        cv2.drawContours(mask, [c], -1, 1, -1, offset=(-left,-top))
        ring = cv2.dilate(mask, np.ones((23,23),np.uint8)) - mask
        if not ring.any() or np.mean(region[mask>0])-np.median(region[ring>0]) < 38-.25*sensitivity:
            continue
        outline = cv2.approxPolyDP(c, 1., True)[:,0]
        if len(outline) >= 3:
            found.append(np.rint(outline/scale).astype(int).tolist())
        if len(found) == 60:
            break
    return found


def restore(image, edits):
    if not edits:
        return image
    import cv2
    rgb = np.array(image.convert('RGB'))
    h, w = rgb.shape[:2]
    for edit in edits:
        mode = edit['mode']
        if mode == 'light':
            # Estimate broad illumination on a thumbnail, retaining channel contrast.
            small = cv2.resize(rgb, (max(1, w//16), max(1, h//16)), interpolation=cv2.INTER_AREA)
            field = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), (0, 0), max(1, min(small.shape[:2])/8))
            offset = int(np.median(field)) - cv2.resize(field, (w, h)).astype(np.int16)
            rgb = np.clip(rgb + offset[:, :, None], 0, 255).astype(np.uint8)
            continue
        if mode == 'edge':
            # Only pure black/white padding touching an outside edge.
            pad = ((rgb.max(2) == 0) | (rgb.min(2) == 255)).astype(np.uint8)
            _, labels = cv2.connectedComponents(pad)
            ids = np.unique(np.r_[labels[0], labels[-1], labels[:, 0], labels[:, -1]])
            mask = np.isin(labels, ids[ids != 0]).astype(np.uint8)
            if 0 < mask.sum() < mask.size * .15:
                rgb = cv2.inpaint(rgb, mask, 4, cv2.INPAINT_TELEA)
            continue
        r = edit['radius']
        pts = np.asarray(edit['points'], np.int32)
        left, top = np.maximum(0, pts.min(0)-r-10)
        right, bottom = np.minimum([w, h], pts.max(0)+r+11)
        crop = rgb[top:bottom, left:right]
        mask = np.zeros(crop.shape[:2], np.uint8)
        local = pts - np.array([left, top], np.int32)
        if mode == 'glare':
            cv2.fillPoly(mask, [local], 255)
            mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r+1,2*r+1)))
        elif len(local) == 1:
            cv2.circle(mask, tuple(local[0]), r, 255, -1)
        else:
            cv2.polylines(mask, [local], False, 255, 2*r)
        if mode == 'clone':
            dx, dy = np.array(edit['source']) - pts[0]
            y, x = np.nonzero(mask)
            sx, sy = x + left + dx, y + top + dy
            ok = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
            crop[y[ok], x[ok]] = rgb[sy[ok], sx[ok]]
        elif mode in ('glare', 'bubble') and not mask.all():
            # Match background grain using only high-frequency residuals from the rim.
            rim = cv2.dilate(mask, np.ones((15,15),np.uint8)) == 0
            if mode == 'glare' and rim.any():
                # Avoid dragging saturated streaks from the boundary into the fill.
                # Interpolate four robust background estimates across the patch.
                ch, cw = mask.shape
                corners = []
                for sy in (slice(0,ch//2), slice(ch//2,None)):
                    for sx in (slice(0,cw//2), slice(cw//2,None)):
                        samples = crop[sy,sx][rim[sy,sx]]
                        corners.append(np.median(samples if len(samples) else crop[rim],axis=0))
                grid = np.asarray(corners,np.float32).reshape(2,2,3)
                filled = cv2.resize(grid,(cw,ch)).round().astype(np.uint8)
                filled[mask==0] = crop[mask==0]
            else:
                filled = cv2.inpaint(crop, mask, 5, cv2.INPAINT_NS)
            if rim.any():
                noise = (crop.astype(np.int16) - cv2.GaussianBlur(crop,(5,5),1))[rim]
                jitter = np.random.default_rng(0).choice(noise, int(np.count_nonzero(mask)), axis=0)
                filled[mask>0] = np.clip(filled[mask>0] + jitter.clip(-4,4), 0, 255)
            crop[:] = filled
        elif not mask.all():
            crop[:] = cv2.inpaint(crop, mask, 4, cv2.INPAINT_TELEA)
    return Image.fromarray(rgb)


def checked_edits(edits, size):
    w, h = size
    def valid(p):
        return (isinstance(p, (tuple, list)) and len(p) == 2 and
                all(type(n) is int and 0 <= n < limit for n, limit in zip(p, size)))
    if not isinstance(edits, list) or len(edits) > 500:
        raise ValueError('Invalid retouch history')
    for e in edits:
        if not isinstance(e, dict) or e.get('mode') not in ('heal','clone','light','edge','bubble','glare'):
            raise ValueError('Invalid retouch mode')
        if e['mode'] in ('light','edge'):
            continue
        if not (type(e.get('radius')) is int and 1 <= e['radius'] <= max(w,h,200)
                and isinstance(e.get('points'), list) and 1 <= len(e['points']) <= 10000
                and (e['mode'] != 'glare' or (len(e['points']) >= 3 and e['radius'] <= 50))
                and all(valid(p) for p in e['points'])
                and (e['mode'] != 'clone' or valid(e.get('source')))):
            raise ValueError('Invalid retouch coordinates')
    return edits

class RetouchPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.edits = []
        layout = QVBoxLayout(self)
        self.mode = QComboBox()
        for mode in ('heal', 'clone', 'bubble', 'glare'):
            self.mode.addItem(tr('repair_'+mode), mode)
        layout.addWidget(self.mode)
        def labeled_spin(label_key, spin, suffix=None):
            row = QWidget()
            hbox = QHBoxLayout(row)
            hbox.setContentsMargins(0, 0, 0, 0)
            hbox.setSpacing(6)
            hbox.addWidget(QLabel(tr(label_key).strip()))
            hbox.addWidget(spin, 1)
            if suffix:
                hbox.addWidget(QLabel(suffix))
            layout.addWidget(row)
            return row

        self.radius = QSpinBox()
        self.radius.setRange(1, 150)
        self.radius.setValue(12)
        self.radius_row = labeled_spin('repair_radius', self.radius, 'px')
        self.sensitivity = QSpinBox()
        self.sensitivity.setRange(1, 100)
        self.sensitivity.setValue(50)
        self.sensitivity.valueChanged.connect(self.change_mode)
        self.sensitivity_row = labeled_spin('repair_sensitivity', self.sensitivity)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        def button(key, fn):
            b = QPushButton(tr('repair_'+key))
            b.clicked.connect(fn)
            layout.addWidget(b)
            return b
        self.scan = button('scan', self.find)
        self.apply_all = button('apply_all', lambda: self.apply_candidates())
        button('light', lambda: self.add({'mode':'light'}))
        button('edge', lambda: self.add({'mode':'edge'}))
        self.mark = QCheckBox(tr('repair_mark'))
        self.mark.toggled.connect(lambda: win.gel.update())
        layout.addWidget(self.mark)
        compare = button('compare', lambda: None)
        compare.pressed.connect(self.before)
        compare.released.connect(lambda: win._refresh_display())
        self.count = QLabel()
        layout.addWidget(self.count)
        button('last', lambda: self.replace(self.edits[:-1]))
        button('clear', lambda: self.replace([]))
        note = QLabel(tr('repair_note'))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.change_mode()
        win.gel.retouch = self
        win.gel.installEventFilter(self)

    def reset_pointer(self):
        self.stroke = []
        self.source = None
        self.rings = []
        self.glare = []
        self.apply_all.setEnabled(False)

    def load(self, edits):
        self.reset_pointer()
        self.edits = checked_edits(edits, self.win._orig.size) if edits else []
        self.count.setText(tr('repair_count', n=len(self.edits)))

    def change_mode(self):
        self.reset_pointer()
        mode = self.mode.currentData()
        self.hint.setText(tr('repair_hint_'+mode))
        detect = mode in ('bubble','glare')
        self.scan.setVisible(detect)
        self.apply_all.setVisible(detect)
        self.scan.setText(tr('repair_scan_glare' if mode == 'glare' else 'repair_scan'))
        self.sensitivity_row.setVisible(detect)
        self.radius_row.setVisible(not detect)
        self.win.gel.update()

    def before(self):
        from .imaging import pil_to_pixmap
        if self.win._orig is not None:
            raw = self.win._apply_color_pipeline(self.win._orig)
            self.win.gel.set_image(pil_to_pixmap(raw), raw.size)

    def replace(self, edits):
        if self.win._orig is None or self.edits == edits:
            return
        self.edits = edits
        self.count.setText(tr('repair_count', n=len(edits)))
        self.win._commit_document_state()
        self.win._refresh_display()
        self.win._refresh_title()

    def add(self, edit):
        if self.win._orig is None:
            return
        if len(self.edits) >= 500:
            self.win.status.showMessage(tr('repair_limit'), 4000)
            return
        self.replace(self.edits + [edit])

    def find(self):
        if self.win._display is not None:
            self.reset_pointer()
            if self.mode.currentData() == 'glare':
                self.glare = reflections(self.win._display, self.sensitivity.value())
            else:
                self.rings = bubbles(self.win._display, self.sensitivity.value())
            self.apply_all.setEnabled(bool(self.rings or self.glare))
            self.win.status.showMessage(tr('repair_found', n=len(self.rings)+len(self.glare)), 4000)
            self.win.gel.update()

    def candidate_edit(self, mode, candidate):
        if mode == 'bubble':
            x, y, r = candidate
            points, radius = [[x,y]], r+3
        else:
            points = candidate
            rect = QPolygonF([QPointF(*p) for p in points]).boundingRect()
            radius = min(50, max(4, round(max(rect.width(), rect.height())*.12)))
        xs, ys = zip(*points)
        for lane in self.win.lanes:
            if lane.x2 < min(xs)-radius or lane.x1 > max(xs)+radius:
                continue
            if lane.peak_bounds is not None and any(
                    b >= min(ys)-radius and a <= max(ys)+radius for a,b in lane.peak_bounds):
                return None
        return dict(mode=mode, points=points, radius=radius)

    def apply_candidates(self, candidate=None):
        mode = self.mode.currentData()
        group = self.rings if mode == 'bubble' else self.glare
        if not group or self.win._orig is None:
            return
        selected = group if candidate is None else [candidate]
        edits = []
        for item in selected:
            edit = self.candidate_edit(mode, item)
            if edit is not None:
                edits.append(edit)
        if not edits:
            self.win.status.showMessage(tr('repair_overlap'), 6000)
            return
        if len(self.edits)+len(edits) > 500:
            self.win.status.showMessage(tr('repair_limit'), 4000)
            return
        skipped = len(selected)-len(edits)
        if candidate is None:
            self.reset_pointer()
        else:
            group.remove(candidate)
            self.apply_all.setEnabled(bool(group))
        self.replace(self.edits + edits)
        if candidate is None:
            self.win.status.showMessage(tr('repair_applied', n=len(edits), skipped=skipped), 6000)

    def eventFilter(self, gel, event):
        kind = event.type()
        if kind not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick,
                        QEvent.MouseMove, QEvent.MouseButtonRelease):
            return False
        if getattr(self.win, '_active_tool', '') != 'repair' or gel._pm is None:
            return False
        if kind == QEvent.MouseMove and not self.stroke:
            return False
        w, h = gel._img_size
        x, y = gel._wpos_to_img(event.x(), event.y())
        point = [min(w-1, max(0, int(x))), min(h-1, max(0, int(y)))]
        mode = self.mode.currentData()
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if not gel._rect.contains(event.pos()):
                return False
            if mode == 'clone' and event.button() == Qt.RightButton:
                self.source = point
            elif event.button() != Qt.LeftButton:
                return False
            elif mode == 'glare':
                for outline in self.glare:
                    polygon = QPolygonF([QPointF(*p) for p in outline])
                    if polygon.containsPoint(QPointF(x,y), Qt.OddEvenFill):
                        self.apply_candidates(outline)
                        break
            elif mode == 'bubble':
                for ring in self.rings:
                    cx, cy, r = ring
                    if (cx-x)**2 + (cy-y)**2 <= r*r:
                        self.apply_candidates(ring)
                        break
            elif mode == 'clone' and self.source is None:
                self.source = point
            else:
                self.stroke = [point]
        elif self.stroke:
            if kind == QEvent.MouseButtonRelease and event.button() != Qt.LeftButton:
                return False
            if point != self.stroke[-1] and len(self.stroke) < 10000:
                self.stroke.append(point)
            if kind == QEvent.MouseButtonRelease:
                edit = dict(mode=mode, points=self.stroke, radius=self.radius.value())
                if mode == 'clone':
                    edit['source'] = self.source
                self.stroke = []
                self.add(edit)
        else:
            return False
        gel.update()
        return True

    def draw(self, painter, gel):
        if getattr(self.win, '_active_tool', '') != 'repair':
            return
        painter.save()
        painter.setClipRect(gel._rect)
        scale = gel._rect.width() / gel._img_size[0]
        def pos(p):
            return QPointF(gel._ix_to_wx(p[0]), gel._iy_to_wy(p[1]))
        def path(points, radius, color):
            painter.setPen(QPen(QColor(color), max(1., 2*radius*scale), Qt.SolidLine, Qt.RoundCap))
            last = pos(points[0])
            painter.drawPoint(last)
            for p in points[1:]:
                here = pos(p)
                painter.drawLine(last, here)
                last = here
        if self.mark.isChecked():
            for e in self.edits:
                if 'points' in e:
                    path(e['points'], e['radius'], '#66ff7050')
        if self.stroke:
            path(self.stroke, self.radius.value(), '#8000dfff')
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor('#ff629e'), 2))
        for outline in self.glare:
            painter.drawPolygon(QPolygonF([pos(p) for p in outline]))
        painter.setPen(QPen(QColor('#ffbd38'), 2))
        for cx, cy, r in self.rings:
            painter.drawEllipse(pos((cx,cy)), r*scale, r*scale)
        if self.source:
            painter.drawEllipse(pos(self.source), 5., 5.)
        painter.restore()
