"""Measure source pixels once, while detection stays in edited coordinates.

No resampled intensities or reflected/padded border pixels enter the integral.
Coordinate buffers are restricted to strips of each band's source bounding box.
"""
import numpy as np
from dataclasses import dataclass, fields

from .imaging import reference_curve


PIXEL_OPS = {'rotate', 'flip', 'crop', 'fine_rotate', 'bow_correct',
             'reference_bow', 'shear_correct', 'warp', 'invert_colors'}

BASELINE_METHODS = ('linear', 'mean', 'minimum')
FIT_METHODS = ('gaussian', 'lorentzian', 'pseudo_voigt')
AREA_METHODS = ('sum', 'trapezoid', 'simpson', 'pchip', *FIT_METHODS)


@dataclass(frozen=True)
class PeakAreaSettings:
    method: str = 'sum'
    center_shift: float = 3.
    min_width: float = 1.
    max_width: float = 0.  # 0: use detected interval width
    min_r2: float = .8
    loss: str = 'linear'
    robust_percent: float = 10.
    mix_percent: float = -1.  # -1: fit the Lorentzian height fraction

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict): return cls()
        default = cls()
        out = {}
        for field in fields(cls):
            name = field.name
            v = value.get(name)
            if name == 'method':
                out[name] = v if v in AREA_METHODS else default.method
            elif name == 'loss':
                out[name] = v if v in ('linear', 'soft_l1') else default.loss
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                low, high = {
                    'center_shift': (0., 100.), 'min_width': (.5, 1000.),
                    'max_width': (0., 10000.), 'min_r2': (0., 1.),
                    'robust_percent': (1., 100.), 'mix_percent': (-1., 100.),
                }[name]
                if np.isfinite(v): out[name] = float(np.clip(v, low, high))
        return cls(**out)


def _peak_shape(method, x, center, fwhm, fraction=0.5):
    u = (x-center)*2/fwhm
    if method == 'gaussian':
        return np.exp(-np.log(2)*u*u)
    if method == 'lorentzian':
        return 1/(1+u*u)
    return (1-fraction)*np.exp(-np.log(2)*u*u) + fraction/(1+u*u)


# Five-point Gauss–Legendre nodes/weights on a single pixel's unit interval.
_FIT_NODES = np.array([-.453089922969, -.269234655053, 0., .269234655053, .453089922969])
_FIT_WEIGHTS = np.array([.118463442528, .239314335250, .284444444444, .239314335250, .118463442528])


def integrate_peak(signal, baseline, settings=None, *, peak=None, weights=None, trace=None):
    """Integrate nonnegative net signal (direct) or fit the signed profile.

    Source-mapped rows carry their actual source-pixel counts; empty rows
    supply no observations or area. Bad fits are NaN, never a silent sum.
    """
    config = settings or PeakAreaSettings()
    residual = np.asarray(signal, dtype=float) - baseline
    weight = np.ones(len(residual)) if weights is None else np.asarray(weights, dtype=float)
    net = np.maximum(residual, 0)*weight
    method = config.method
    if method == 'sum' or (method not in FIT_METHODS and len(net) < 2):
        return float(net.sum())
    if method not in FIT_METHODS:
        from scipy.integrate import simpson, trapezoid
        if method == 'trapezoid':
            return float(trapezoid(net))
        if method == 'simpson':
            # A final trapezoid for an unmatched interval keeps all weights
            # nonnegative on narrow, sharply peaked bands.
            if len(net) % 2 == 0:
                return float(simpson(net[:-1]) + trapezoid(net[-2:]))
            return float(simpson(net))
        from scipy.interpolate import PchipInterpolator
        return float(PchipInterpolator(np.arange(len(net)), net).integrate(0, len(net)-1))

    from scipy.optimize import least_squares
    x = np.arange(len(residual), dtype=float)
    use = weight > 0
    x_obs, y_obs = x[use], residual[use]
    free_mix = method == 'pseudo_voigt' and config.mix_percent < 0
    n_parameters = 2 + int(config.center_shift > 0) + int(free_mix)
    upper_width = min(float(len(x)), config.max_width or len(x))
    if (len(x_obs) <= n_parameters or not np.isfinite(y_obs).all()
            or y_obs.max() <= 0 or config.min_width >= upper_width):
        return float('nan')
    guess = float(np.clip(peak if peak is not None else x_obs[y_obs.argmax()], x_obs[0], x_obs[-1]))
    height = float(y_obs.max())
    scaled = y_obs/height
    w_obs = weight[use]
    w_obs = w_obs / w_obs.mean()
    sqrt_w = np.sqrt(w_obs)
    p0 = [1., (config.min_width+upper_width)/2]
    lower, upper = [0., config.min_width], [np.inf, upper_width]
    if config.center_shift > 0:
        p0.append(guess)
        lower.append(max(x_obs[0], guess-config.center_shift))
        upper.append(min(x_obs[-1], guess+config.center_shift))
    if free_mix:
        p0.append(.5); lower.append(0.); upper.append(1.)

    def shape(points, p):
        center = p[2] if config.center_shift > 0 else guess
        fraction = p[-1] if free_mix else max(0., config.mix_percent/100.)
        return p[0]*_peak_shape(method, points, center, p[1], fraction)

    try:
        fit = least_squares(lambda p: sqrt_w*(shape(x_obs, p)-scaled), p0,
                            bounds=(lower, upper), loss=config.loss,
                            f_scale=config.robust_percent/100, max_nfev=100)
    except (ValueError, FloatingPointError):
        return float('nan')
    ss_tot = float(w_obs @ (scaled-np.average(scaled, weights=w_obs))**2)
    r2 = 1-float(fit.fun @ fit.fun)/ss_tot if ss_tot > 0 else float('-inf')
    if trace is not None:
        trace.update(fit_r2=r2)
    if not fit.success or not np.isfinite(r2) or r2 < config.min_r2:
        return float('nan')
    if trace is not None:
        trace['fitted'] = shape(x, fit.x)*height + baseline
    pixel_integrals = shape(x_obs[:, None]+_FIT_NODES, fit.x) @ _FIT_WEIGHTS
    return float(height*np.dot(weight[use], pixel_integrals))


def band_baseline(signal, method='linear'):
    """Local baseline for a single band over the same detected interval."""
    left, right = float(signal[0]), float(signal[-1])
    if method == 'mean':
        return np.full(len(signal), (left+right)/2)
    if method == 'minimum':
        return np.full(len(signal), min(left, right))
    return np.linspace(left, right, len(signal))


def write_quantitation_source(archive, source, geometry):
    if source is None:
        return
    import zipfile
    from PIL import Image
    with archive.open(zipfile.ZipInfo('quant_source.png'), 'w', force_zip64=True) as stream:
        Image.fromarray(source, 'L').save(stream, format='PNG')
    archive.writestr('quant_geometry.json', geometry)


class SourceQuantitation:
    def __init__(self, gray, operations, invertible_colors=True):
        self.gray = gray
        self.steps = []
        self.inverted = False
        h, w = gray.shape
        for name, p in operations:
            if name not in PIXEL_OPS:
                continue
            ow, oh = w, h
            matrix = None
            if name == 'invert_colors':
                self.inverted ^= invertible_colors
                continue
            if name == 'rotate':
                deg = p['deg'] % 360
                if deg == 90:
                    matrix = [[0, -1, h-1], [1, 0, 0], [0, 0, 1]]
                    ow, oh = h, w
                elif deg == 270:
                    matrix = [[0, 1, 0], [-1, 0, w-1], [0, 0, 1]]
                    ow, oh = h, w
                elif deg == 180:
                    matrix = [[-1, 0, w-1], [0, -1, h-1], [0, 0, 1]]
                else:
                    raise ValueError('Unsupported orthogonal rotation')
            elif name == 'fine_rotate':
                angle = np.deg2rad(p['deg']); c, s = np.cos(angle), np.sin(angle)
                cx, cy = (w-1)/2, (h-1)/2
                matrix = [[c, -s, cx-c*cx+s*cy],
                          [s, c, cy-s*cx-c*cy], [0, 0, 1]]
            elif name == 'flip':
                matrix = ([[-1, 0, w-1], [0, 1, 0], [0, 0, 1]] if p['dir'] == 'h'
                          else [[1, 0, 0], [0, -1, h-1], [0, 0, 1]])
            elif name == 'crop':
                l, t, r, b = p['box']; ow, oh = r-l, b-t
                matrix = [[1, 0, -l], [0, 1, -t], [0, 0, 1]]
            elif name == 'warp':
                import cv2
                src = np.asarray(p['corners'], dtype=np.float32)
                tl, tr, br, bl = src
                ow = max(round(max(np.linalg.norm(tr-tl), np.linalg.norm(br-bl))), 10)
                oh = max(round(max(np.linalg.norm(bl-tl), np.linalg.norm(br-tr))), 10)
                dst = np.float32([[0, 0], [ow-1, 0], [ow-1, oh-1], [0, oh-1]])
                matrix = cv2.getPerspectiveTransform(src, dst)
            if matrix is not None:
                matrix = np.asarray(matrix, dtype=float)
                inverse = np.linalg.inv(matrix)
            else:
                inverse = None
            self.steps.append((name, p, w, h, ow, oh, matrix, inverse))
            w, h = ow, oh
        self.size = w, h

    @staticmethod
    def _matrix(x, y, m):
        den = m[2, 0]*x + m[2, 1]*y + m[2, 2]
        with np.errstate(divide='ignore', invalid='ignore'):
            return ((m[0, 0]*x + m[0, 1]*y + m[0, 2])/den,
                    (m[1, 0]*x + m[1, 1]*y + m[1, 2])/den)

    @staticmethod
    def _nonlinear(x, y, step, reverse):
        name, p, w, h = step[:4]
        if name in ('bow_correct', 'reference_bow'):
            if name == 'bow_correct':
                shift = float(p['amount'])*((x-w/2)/(w/2))**2
            else:
                curve = reference_curve(p['points'], x)
                baseline = p.get('baseline')
                shift = (np.mean(np.asarray(p['points'])[:, 1])-curve if baseline is None
                         else curve-baseline)
            return x, y-shift if reverse else y+shift
        if name != 'shear_correct':
            raise ValueError('Unknown geometry operation: '+name)
        amount, vertical, taper = p['amount'], p.get('vertical', 0), p.get('trapezoid', 0)
        a = 1-max(float(taper), 0)/100
        b = 1+min(float(taper), 0)/100
        if reverse:
            if taper:
                yy = y/max(h-1, 1)
                yy = a*yy/(b+(a-b)*yy)
                x = (w-1)/2+(x-(w-1)/2)*(a+(b-a)*yy)
                y = yy*max(h-1, 1)
            y = y-float(vertical)*((x-w/2)/max(w-1, 1))
            x = x-float(amount)*((y-h/2)/max(h-1, 1))
        else:
            x = x+float(amount)*((y-h/2)/max(h-1, 1))
            y = y+float(vertical)*((x-w/2)/max(w-1, 1))
            if taper:
                yy = y/max(h-1, 1)
                x = (w-1)/2+(x-(w-1)/2)/(a+(b-a)*yy)
                y = b*yy/(a-(a-b)*yy)*max(h-1, 1)
        return x, y

    def map(self, x, y, reverse=False):
        x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        valid = np.isfinite(x) & np.isfinite(y)
        for step in (reversed(self.steps) if reverse else self.steps):
            name, p, w, h, ow, oh, matrix, inverse = step
            if matrix is None:
                x, y = self._nonlinear(x, y, step, reverse)
            else:
                x, y = self._matrix(x, y, inverse if reverse else matrix)
            vw, vh = (w, h) if reverse else (ow, oh)
            valid &= np.isfinite(x) & np.isfinite(y)
            valid &= (x >= -.5) & (x < vw-.5) & (y >= -.5) & (y < vh-.5)
        return x, y, valid

    def measure(self, x1, x2, top, bottom, *, raw=False, trace=None, baseline='linear',
                integration=None, peak=None):
        """Return (width-normalized integral, source-pixel volume).

        Background is the line joining original intensities at the two detected
        band edges. Empty rows caused by enlargement are interpolated only for
        background estimation; they contribute no signal/area.
        """
        if bottom < top or (bottom == top and not raw):
            return 0., 0.
        # Sample the entire outline: curved edges need more than four corners.
        xx = np.linspace(x1-.5, x2+.5, max(2, x2-x1+2))
        yy = np.linspace(top-.5, bottom+.5, max(2, bottom-top+2))
        px = np.concatenate((xx, xx, np.full_like(yy, x1-.5), np.full_like(yy, x2+.5)))
        py = np.concatenate((np.full_like(xx, top-.5), np.full_like(xx, bottom+.5), yy, yy))
        sx, sy, _ = self.map(px, py, reverse=True)
        finite = np.isfinite(sx) & np.isfinite(sy)
        if not finite.any():
            return 0., 0.
        h, w = self.gray.shape
        left = max(0, int(np.floor(sx[finite].min()))-2)
        right = min(w, int(np.ceil(sx[finite].max()))+3)
        first = max(0, int(np.floor(sy[finite].min()))-2)
        last = min(h, int(np.ceil(sy[finite].max()))+3)
        n = bottom-top+1
        sums, counts = np.zeros(n), np.zeros(n)
        raw_sum = 0.
        for start in range(first, last, 64):
            end = min(start+64, last)
            ox, oy = np.meshgrid(np.arange(left, right), np.arange(start, end))
            dx, dy, valid = self.map(ox, oy)
            valid &= (dx >= x1-.5) & (dx < x2+.5) & (dy >= top-.5) & (dy < bottom+.5)
            if not valid.any():
                continue
            bins = np.clip(np.floor(dy[valid]-top+.5).astype(int), 0, n-1)
            pixels = self.gray[start:end, left:right][valid].astype(float)
            raw_sum += pixels.sum()
            signal = pixels if self.inverted else 255-pixels
            sums += np.bincount(bins, weights=signal, minlength=n)
            counts += np.bincount(bins, minlength=n)
        populated = counts > 0
        if not populated.any():
            return (float('nan') if integration and integration.method in FIT_METHODS else 0.), 0.
        rows = np.arange(n)
        means = np.interp(rows, rows[populated], sums[populated]/counts[populated])
        background = band_baseline(means, baseline)
        if trace is not None:
            trace.update(signal=means, baseline=background, populated=populated)
        volume = integrate_peak(means, background, integration,
                                peak=None if peak is None else peak-top, weights=counts, trace=trace)
        # Original transverse length, not the stretched display width.
        tx, ty, _ = self.map(xx, np.full_like(xx, (top+bottom)/2), reverse=True)
        width = float(np.hypot(np.diff(tx), np.diff(ty)).sum())
        return volume/max(width, 1e-9), raw_sum if raw else volume

    def apply(self, lanes, *, raw=False, baseline='linear', integration=None, previous=None):
        for lane in lanes:
            if lane.peak_bounds is None:
                continue
            lane.quant_traces = [{} for _ in lane.peak_bounds] if raw else None
            cached = previous.get(lane, {}) if previous else {}
            values = []
            for i, (t, b) in enumerate(lane.peak_bounds):
                peak = int(lane.peaks[i]) if lane.peaks is not None else None
                saved = cached.get((int(t), int(b), peak))
                if raw and saved is not None:
                    lane.quant_traces[i] = saved[2]
                    values.append(saved[:2])
                else:
                    values.append(self.measure(lane.x1, lane.x2, int(t), int(b), raw=raw,
                                               trace=lane.quant_traces[i] if raw else None,
                                               baseline=baseline, integration=integration, peak=peak))
            lane.peak_area = np.array([v[0] for v in values])
            lane.peak_volume = np.array([v[1] for v in values])
