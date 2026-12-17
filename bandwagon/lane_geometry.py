"""Shared checks for inclusive lane pixel ranges."""
import math
import numpy as np


def _measure_profile_support(local, threshold_ratio, min_amplitude):
    """Find dominant band interval (lo, hi, reliable) in a 1D partition profile."""
    floor = float(np.percentile(local, 15))
    amplitude = float(local.max() - floor)
    if amplitude <= min_amplitude:
        return None
    peak = int(np.argmax(local))
    threshold = floor + amplitude * threshold_ratio
    indices = np.flatnonzero(local > threshold)
    if len(indices) == 0:
        return None
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
    interior = [g for g in groups if 3 <= len(g) <= len(local) * .90
                and g[0] > 0 and g[-1] < len(local) - 1]
    # A dark frame edge must not win over an isolated interior lane.
    if interior:
        group = max(interior, key=lambda g: float(np.sum(local[g] - floor)))
    else:
        group = next(g for g in groups if peak in g)
    lo, hi = int(group[0]), int(group[-1])
    measured = hi - lo + 1
    # A clipped plateau is not trustworthy as a reference width.
    reliable = lo > 0 and hi < len(local) - 1 and 3 <= measured <= len(local) * .90
    return lo, hi, reliable


def _strip_border_walls(sub, at_left, at_right):
    """Zero persistent vertical wall columns hugging outer image boundaries."""
    cols = sub.shape[1]
    if cols < 6 or not (at_left or at_right):
        return sub
    persist = np.percentile(sub, 20, axis=0)
    wall_floor = max(2.0, float(np.percentile(sub, 98)) * .08)
    limit = cols // 3
    left_cut = 0
    if at_left:
        while left_cut < limit and persist[left_cut] > wall_floor:
            left_cut += 1
    right_cut = 0
    if at_right:
        while right_cut < limit and persist[cols - 1 - right_cut] > wall_floor:
            right_cut += 1
    if left_cut == 0 and right_cut == 0:
        return sub
    cleaned = sub.copy()
    if left_cut:
        cleaned[:, :left_cut] = 0
    if right_cut:
        cleaned[:, cols - right_cut:] = 0
    return cleaned


def fit_lane_widths_2d(gray, partitions, yrange=None, sensitivity=50):
    """Fit lane analysis windows from 2D active-band rows rather than an all-row mean.

    Measuring bands only on rows where dark bands actually appear avoids
    diluting sparse or single-band lanes into background noise, while gentle
    comb regularization prevents faint lanes from collapsing into narrow slivers.
    """
    from bandwagon.imaging import lane_band_residual
    arr = np.asarray(gray)
    if arr.ndim != 2 or arr.shape[0] < 1 or arr.shape[1] < 1 or not np.isfinite(arr).all():
        return None
    width = arr.shape[1]
    if not valid_lane_spans(partitions, width):
        return None
    residual, xs = lane_band_residual(arr, len(partitions), yrange=yrange, sensitivity=sensitivity)
    supports = []
    for left, right in partitions:
        ix = np.flatnonzero((xs >= left) & (xs <= right))
        if len(ix) < 3:
            supports.append(None)
            continue
        sub = _strip_border_walls(residual[:, ix], left == 0, right == width - 1)
        row_peak = sub.max(axis=1)
        peak_max = float(row_peak.max())
        if peak_max <= 1.0:
            supports.append(None)
            continue
        active = row_peak > max(1.0, peak_max * .15)
        profile = np.percentile(sub[active], 85, axis=0)
        support = _measure_profile_support(profile, .16, max(1.0, abs(float(profile.max())) * .12))
        if support is None:
            supports.append(None)
            continue
        lo, hi, reliable = support
        x_lo, x_hi = int(xs[ix[lo]]), int(xs[ix[hi]])
        supports.append((x_lo, x_hi, reliable))

    reliable_widths = []
    for item in supports:
        if item is not None and item[2]:
            w = item[1] - item[0] + 1
            reliable_widths.append(w + max(2, int(round(w * .08))))
    if not reliable_widths:
        return list(partitions)

    ref_width = float(np.percentile(reliable_widths, 60))
    lo_clip, hi_clip = ref_width * .78, ref_width * 1.35
    result = []
    for (left, right), support in zip(partitions, supports):
        if support is None:
            lane_w = int(round(ref_width))
            centre = (left + right) / 2
        else:
            measured = support[1] - support[0] + 1
            measured += max(2, int(round(measured * .08)))
            raw_w = measured if support[2] else ref_width
            lane_w = int(round(np.clip(raw_w, lo_clip, hi_clip)))
            centre = (support[0] + support[1]) / 2
        lane_w = min(lane_w, right - left + 1)
        start = max(left, min(right - lane_w + 1, int(round(centre - (lane_w - 1) / 2))))
        result.append((start, start + lane_w - 1))
    return result if valid_lane_spans(result, width, count=len(partitions)) else None


def signal_lane_spans(signal, partitions, marker_index=None, *, independent=False,
                      gray=None, yrange=None, sensitivity=50):
    """Fit analysis windows inside search partitions, allowing unused margins.

    The marker's measured signal width is a prior, not a forced common width.
    Reliable broader support can expand it by at most 25%. A narrow band alone
    is not evidence that the whole lane should shrink. Without a reliable
    marker, use the median measured lane width as the prior. Flat or
    ambiguous evidence leaves the partition unchanged rather than inventing a
    narrow band. Search partitions are disjoint, so fitted windows cannot overlap.

    With independent=True, use each reliable local width as measured instead
    of limiting its growth relative to the reference. When ``gray`` is supplied,
    use 2D active-band measurement via ``fit_lane_widths_2d``.
    """
    if gray is not None:
        return fit_lane_widths_2d(gray, partitions, yrange=yrange, sensitivity=sensitivity)
    signal = np.asarray(signal, dtype=float)
    if signal.ndim != 1 or not np.isfinite(signal).all() or not valid_lane_spans(partitions, len(signal)):
        return None
    supports = []
    for left, right in partitions:
        local = signal[left:right + 1]
        support = _measure_profile_support(local, .20, max(.002, abs(float(local.max())) * .12))
        supports.append(None if support is None else (left + support[0], left + support[1], support[2]))
    reference = supports[marker_index] if marker_index is not None and 0 <= marker_index < len(supports) else None
    if reference is not None and reference[2]:
        target = reference[1] - reference[0] + 1
    else:
        widths = [item[1] - item[0] + 1 for item in supports if item is not None and item[2]]
        target = int(round(float(np.median(widths)))) if widths else None
    if target is None:
        return list(partitions)
    # A small shoulder allowance avoids truncating the threshold crossing.
    target += max(2, int(round(target * .08)))
    result = []
    for (left, right), support in zip(partitions, supports):
        width = target
        if support is not None and support[2]:
            measured = support[1] - support[0] + 1
            measured += max(2, int(round(measured * .08)))
            width = measured if independent else int(round(np.clip((target + measured) / 2, target, target * 1.25)))
        # A narrow partition constrains only its own lane, not every lane.
        width = min(width, right - left + 1)
        centre = (left + right) / 2 if support is None else (support[0] + support[1]) / 2
        start = max(left, min(right - width + 1, int(round(centre - (width - 1) / 2))))
        result.append((start, start + width - 1))
    return result if valid_lane_spans(result, len(signal), count=len(partitions)) else None


def resize_lane_spans(spans, width, percent):
    """Scale around each fixed centre without crossing neighbours or image edges."""
    if not valid_lane_spans(spans, width):
        return None, 0
    result = list(spans)
    order = sorted(range(len(spans)), key=lambda i: spans[i][0])
    limited = 0
    for pos, i in enumerate(order):
        left, right = spans[i]
        current = right - left + 1
        delta = max(-((current-1)//2), round(current * (percent-100) / 200))
        if delta > 0:
            room_left = left if pos == 0 else (left-spans[order[pos-1]][1]-1)//2
            room_right = width-1-right if pos == len(order)-1 else (spans[order[pos+1]][0]-right-1)//2
            capped = min(delta, room_left, room_right)
            limited += int(capped < delta)
            delta = capped
        result[i] = (left-delta, right+delta)
    return result, limited


def marker_grid_spans(gray, signal, initial, markers, anchor, yrange=None, sensitivity=50):
    """Fit a comb to image evidence, keeping user-marked windows fixed.

    All coordinates are inclusive and relative to the search region. The
    initial windows are automatic measurements, not user-edited samples.
    """
    n = len(initial)
    width = gray.shape[1]
    if (n < 2 or anchor not in markers or not valid_lane_spans(initial, width)
            or not valid_lane_spans(list(markers.values()), width)
            or any(not 0 <= k < n for k in markers)):
        return None
    signal = np.asarray(signal, dtype=float)
    if signal.shape != (width,) or not np.isfinite(signal).all() or signal.max() <= 0:
        return None
    signal = signal / signal.max()
    x = np.arange(width)
    left, right = markers[anchor]
    origin = (left + right) / 2
    minimum = right - left + 1
    offsets = np.arange(n) - anchor
    nominal = width / n
    pitches = np.linspace(.65, 1.15, 301) * nominal
    grids = origin + pitches[:, None] * offsets
    valid = (grids[:, 0] >= 0) & (grids[:, -1] < width) & (pitches >= 2)
    if not valid.any():
        return None
    grids, pitches = grids[valid], pitches[valid]
    half = pitches[:, None] / 2
    contrast = np.interp(grids, x, signal) - .5 * (
        np.interp(grids - half, x, signal) + np.interp(grids + half, x, signal))
    # Limit the influence of a saturated lane. Prefer the nominal pitch on ties.
    scores = np.clip(contrast, -.3, .3).mean(axis=1)
    best = np.argmax(scores - 1e-8 * abs(pitches / nominal - 1))
    grid, pitch = grids[best], pitches[best]
    measured = np.asarray(initial)
    local = measured.mean(axis=1)

    def support(points):
        gaps = (points[:-1] + points[1:]) / 2
        return np.interp(points, x, signal).mean() - np.interp(gaps, x, signal).mean()

    # A pitch error accumulates at the far end. Do not skip a whole
    # occupied lane unless the grid actually improves centre/gap contrast.
    drift = np.max(abs(grid - local))
    uniform = origin + offsets * nominal
    if scores[best] <= 0 or (pitch < minimum and drift >= nominal
                             and support(grid) <= support(local)):
        centres = local
    elif abs(pitch - nominal) <= .1 * nominal and np.max(abs(uniform - local)) <= .25 * nominal:
        # For an already regular, full-frame comb, damp small peak offsets.
        centres = (uniform + local) / 2
    else:
        cuts = np.floor((grid[:-1] + grid[1:]) / 2).astype(int)
        parts = list(zip(np.r_[0, cuts + 1], np.r_[cuts, width - 1]))
        fitted = fit_lane_widths_2d(gray, parts, yrange, sensitivity)
        if fitted is None:
            return None
        measured = np.asarray(fitted)
        centres = grid + np.clip(measured.mean(axis=1) - grid, -.1 * pitch, .1 * pitch)

    for i, (a, b) in markers.items():
        centres[i] = (a + b) / 2
    if np.any(np.diff(centres) <= 0):
        return None
    cuts = np.floor((centres[:-1] + centres[1:]) / 2).astype(int)
    lo, hi = np.r_[0, cuts + 1], np.r_[cuts, width - 1]
    for i, (a, b) in markers.items():
        if i:
            hi[i - 1] = min(hi[i - 1], a - 1)
        if i + 1 < n:
            lo[i + 1] = max(lo[i + 1], b + 1)
    sizes = np.minimum(np.maximum(measured[:, 1] - measured[:, 0] + 1, minimum), hi - lo + 1)
    starts = np.clip(np.rint(centres - (sizes - 1) / 2), lo, hi - sizes + 1)
    spans = [markers.get(i, (int(a), int(a + size - 1)))
             for i, (a, size) in enumerate(zip(starts, sizes))]
    if any(a >= b for a, b in spans) or not valid_lane_spans(spans, width, count=n):
        return None
    return spans


def valid_lane_spans(spans, width, *, count=None, contiguous=False):
    if width <= 0 or not spans or (count is not None and len(spans) != count):
        return False
    for pair in spans:
        if len(pair) != 2 or any(not math.isfinite(value) or value != int(value) for value in pair):
            return False
        left, right = pair
        if not 0 <= left <= right < width:
            return False
    ordered = sorted(spans)
    for a, b in zip(ordered, ordered[1:]):
        if a[1] >= b[0] or (contiguous and a[1] + 1 != b[0]):
            return False
    return not contiguous or (ordered[0][0] == 0 and ordered[-1][1] == width - 1)


def lane_limits(lanes, lane, width):
    """Nearest neighbours in image order, independent of table ordering."""
    lower, upper = 0, width - 1
    centre = (lane.x1 + lane.x2) / 2
    for other in lanes:
        if other is lane:
            continue
        if (other.x1 + other.x2) / 2 < centre:
            lower = max(lower, other.x2 + 1)
        else:
            upper = min(upper, other.x1 - 1)
    return lower, upper


def regular_lane_spans(reference, count, width, reference_index=None):
    """Repeat a full lane interval without moving or resizing the reference.

    The reference includes the inter-lane spacing (not just the dark band).
    Unused image margins are allowed; clipping or overlapping is not.
    """
    if not isinstance(count, int) or count < 1 or not valid_lane_spans([reference], width):
        return None
    left, right = map(int, reference)
    pitch = right - left + 1
    available_left = left // pitch
    available_right = (width - 1 - right) // pitch
    first_slot = max(0, count - 1 - available_right)
    last_slot = min(count - 1, available_left)
    if first_slot > last_slot:
        return None
    if reference_index is None:
        expected = round(((left + right) / 2 + .5) * count / width - .5)
        reference_index = min(last_slot, max(first_slot, expected))
    if reference_index != int(reference_index) or not first_slot <= reference_index <= last_slot:
        return None
    start = left - int(reference_index) * pitch
    spans = [(start + i * pitch, start + (i + 1) * pitch - 1) for i in range(count)]
    return spans if valid_lane_spans(spans, width, count=count) else None
