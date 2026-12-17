"""젤 영역 자동 인식.

사진에서 염색된 젤 본체를 감싸는 사각형(원근 왜곡 가능)을 찾는다. 예전에는
채널 하나를 Otsu로 이진화한 뒤 첫 번째 통과 결과를 썼는데, 진한 밴드가
임계값을 끌어올려 연한 젤 본체가 배경으로 빠지거나, 용기·비커 테두리가
대신 잡히는 일이 잦았다. 여기서는 다음 순서로 푼다.

1. 배경(조명 기울기·비네팅)을 사진 가장자리에서 시작해 2차 곡면으로 추정하고,
   그것과의 색·명도 차이를 '염색 증거'로 삼는다.
2. 증거를 여러 임계값으로 잘라 후보 사각형을 만든다(여러 조각으로 갈라진 젤은 합쳐서도 시도).
3. 후보마다 '사각형 안의 증거 총량'으로 점수를 매겨 가장 설명력이 큰 것을 고른다.
4. 증거 대부분을 설명하지 못하면(이미 잘린 젤, 구분 불가한 배경 등) 억지로
   자르지 않고 None을 돌려 사용자가 직접 지정하게 한다.
"""
import cv2
import numpy as np

_MAX_SIDE = 640   # 검출은 축소본에서만 한다 — 결과 좌표만 원본으로 환산
_TRAPEZOID_MARGIN = .8   # 직선 맞춤 사각형이 직사각형보다 이만큼 높아야 채택


def _order(points):
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)],
                     pts[np.argmax(s)], pts[np.argmax(d)]], dtype=np.float32)


def _angles_ok(quad, low, high):
    quad = _order(quad)
    for i in range(4):
        a, b = quad[i - 1] - quad[i], quad[(i + 1) % 4] - quad[i]
        norm = np.linalg.norm(a) * np.linalg.norm(b)
        if norm < 1e-6:
            return False
        degrees = np.degrees(np.arccos(np.clip(np.dot(a, b) / norm, -1, 1)))
        if not low <= degrees <= high:
            return False
    return True


def _background(field, seed, valid):
    """2차 곡면 배경. 가장자리 고리(seed)에 큰 가중치를 줘서, 젤이 화면의
    절반 이상을 차지해도 젤 색을 배경으로 학습하지 않게 한다."""
    h, w = field.shape
    step = max(1, min(h, w) // 90)
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    xn, yn = (xs - w / 2.) / w, (ys - h / 2.) / h
    use = valid[::step, ::step]
    if int(use.sum()) < 40:
        return np.full(field.shape, float(np.median(field)), np.float32)
    x, y = xn[use], yn[use]
    design = np.column_stack([np.ones(x.size), x, y, x * x, x * y, y * y])
    z = field[::step, ::step][use].astype(np.float64)
    prior = np.where(seed[::step, ::step][use], 1.0, 0.12)
    weight = prior.copy()
    for _ in range(5):
        coef, *_ = np.linalg.lstsq(design * weight[:, None], z * weight, rcond=None)
        residual = z - design @ coef
        mad = max(1.0, 1.4826 * float(np.median(np.abs(residual))))
        weight = prior / (1.0 + (residual / (2.0 * mad)) ** 2)
    yy, xx = np.mgrid[0:h, 0:w]
    xn, yn = (xx - w / 2.) / w, (yy - h / 2.) / h
    return (coef[0] + coef[1] * xn + coef[2] * yn + coef[3] * xn * xn
            + coef[4] * xn * yn + coef[5] * yn * yn).astype(np.float32)


def _evidence(small):
    """염색 증거 지도와 유효(카메라 프레임이 아닌) 영역."""
    h, w = small.shape[:2]
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB).astype(np.float32)
    lightness, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    # 검은 카메라 프레임·라이트박스 바깥은 증거에서 뺀다. 어두운 회색 젤은 남도록 낮게 잡는다.
    valid = lightness >= max(28., .33 * float(np.percentile(lightness, 90)))
    valid = cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    seed = np.zeros((h, w), bool)
    margin = max(3, int(min(h, w) * .12))
    seed[:margin] = seed[-margin:] = True
    seed[:, :margin] = seed[:, -margin:] = True
    chroma = np.hypot(a - _background(a, seed, valid), b - _background(b, seed, valid))
    darker = np.maximum(_background(lightness, seed, valid) - lightness, 0)
    evidence = cv2.GaussianBlur(np.maximum(chroma, .4 * darker), (0, 0), 1.2)
    evidence[~valid] = 0
    return evidence, valid


def _fit_quad(points, refine=True):
    """minAreaRect로 시작하고, refine이면 네 변을 각각 직선으로 다시 맞춰
    사다리꼴·원근 왜곡을 따라간다. 직선 맞춤이 불안하면 직사각형을 그대로 쓴다."""
    pts = points.astype(np.float32)
    rect = _order(cv2.boxPoints(cv2.minAreaRect(pts)))
    if not refine:
        return rect
    hull = cv2.convexHull(pts).reshape(-1, 2).astype(np.float32)
    # 볼록껍질은 직선 변을 양 끝점으로만 표현하므로, 변을 촘촘히 다시 찍어야
    # 각 변에 점이 충분히 모인다.
    dense = []
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        count = max(2, int(np.linalg.norm(b - a) / 2))
        dense.append(a + (b - a) * np.linspace(0, 1, count, endpoint=False)[:, None])
    hull = np.concatenate(dense)
    # 처음에는 가장 가까운 직사각형 변에 배정하고, 이후에는 맞춘 직선에 다시 배정해
    # 기울어진(사다리꼴) 변의 점이 엉뚱한 변에 섞이지 않게 다듬는다.
    lines = []
    for i in range(4):
        edge = rect[(i + 1) % 4] - rect[i]
        length = float(np.linalg.norm(edge))
        if length < 5:
            return rect
        u = edge / length
        lines.append((float(u[0]), float(u[1]), float(rect[i][0]), float(rect[i][1])))
    for _ in range(3):
        distance = np.stack([np.abs((hull[:, 0] - x0) * -vy + (hull[:, 1] - y0) * vx)
                             for vx, vy, x0, y0 in lines], axis=1)
        nearest = distance.argmin(axis=1)
        sides = [hull[nearest == i] for i in range(4)]
        if any(len(side) < 3 for side in sides):
            return rect
        lines = [tuple(float(v) for v in cv2.fitLine(s, cv2.DIST_HUBER, 0, .01, .01).ravel())
                 for s in sides]
    corners = []
    for i in range(4):
        vx1, vy1, x1, y1 = lines[i]
        vx2, vy2, x2, y2 = lines[(i + 1) % 4]
        det = vx1 * (-vy2) - vy1 * (-vx2)
        if abs(det) < 1e-3:
            return rect
        t = ((x2 - x1) * (-vy2) - (y2 - y1) * (-vx2)) / det
        corners.append([x1 + t * vx1, y1 + t * vy1])
    quad = _order(corners)
    rect_area, quad_area = cv2.contourArea(rect), cv2.contourArea(quad)
    longest = max(float(np.linalg.norm(rect[(i + 1) % 4] - rect[i])) for i in range(4))
    # 사다리꼴은 직사각형보다 면적이 꽤 작고 모서리도 멀리 움직이므로 너그럽게 허용하되,
    # 직선 맞춤이 엉뚱한 곳으로 튄 경우(면적·모서리 이동이 과함)는 직사각형으로 돌아간다.
    if (_angles_ok(quad, 62, 118) and .6 * rect_area <= quad_area <= 1.2 * rect_area
            and np.all(np.linalg.norm(quad - rect, axis=1) < .4 * longest)):
        return quad
    return rect


def _candidates(mask, w, h, refine=True):
    k = max(9, (min(w, h) // 30) | 1)   # 젤 안의 밴드 틈으로 컨투어가 쪼개지지 않게 크게 닫는다
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8), iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = sorted((c for c in found if cv2.contourArea(c) >= .015 * w * h),
                   key=cv2.contourArea, reverse=True)
    out = [_fit_quad(c.reshape(-1, 2), refine) for c in found[:4]]
    # 마커 레인이나 갈라진 밴드 그룹이 별도 조각이면 합친 사각형도 후보로 둔다
    for count in (2, 3, 4):
        if len(found) >= count:
            out.append(_fit_quad(np.concatenate([c.reshape(-1, 2) for c in found[:count]]), refine))
    return out


def _score(quad, compressed, floor, w, h):
    quad = _order(quad)
    if not _angles_ok(quad, 62, 118):
        return None
    area_fraction = cv2.contourArea(quad) / (w * h)
    x0, y0 = quad.min(axis=0)
    x1, y1 = quad.max(axis=0)
    if (not .08 <= area_fraction <= .9) or x1 - x0 < .2 * w or y1 - y0 < .2 * h:
        return None
    sides = [float(np.linalg.norm(quad[(i + 1) % 4] - quad[i])) for i in range(4)]
    across, along = (sides[0] + sides[2]) / 2, (sides[1] + sides[3]) / 2
    if max(across, along) / max(1., min(across, along)) > 3.4:
        return None
    # 사진 테두리를 그대로 둘러싼 사각형은 젤이 아니다
    touching = sum((x0 <= .012 * w, y0 <= .012 * h, x1 >= .988 * w, y1 >= .988 * h))
    if touching >= 3 or (touching >= 2 and area_fraction > .5):
        return None
    canvas = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(canvas, np.round(quad).astype(np.int32), 1)
    inside = canvas.astype(bool)
    positive = np.maximum(compressed - floor, 0)
    recall = float(positive[inside].sum()) / max(float(positive.sum()), 1e-6)
    fill = float(np.mean(compressed[inside] > floor))
    gain = float(np.sum(compressed[inside] - floor)) / (w * h) * 100
    return gain + 18 * recall + 12 * fill - 8 * touching, recall


def _prepare(img_rgb):
    full_h, full_w = img_rgb.shape[:2]
    ratio = min(1.0, _MAX_SIDE / max(full_h, full_w))
    w, h = max(1, round(full_w * ratio)), max(1, round(full_h * ratio))
    small = cv2.resize(img_rgb, (w, h), interpolation=cv2.INTER_AREA) if ratio < 1 else img_rgb
    evidence, valid = _evidence(small)
    if not valid.any():
        return None
    values = evidence[valid]
    quiet = values[values <= np.percentile(values, 50)]
    noise = max(.8, 1.4826 * float(np.median(np.abs(quiet - np.median(quiet)))))
    base = max(2.5, 3. * noise)
    if float(np.percentile(values, 97)) < 1.8 * base:
        return None   # 배경과 구분되는 염색이 없다
    softness = 3. * base
    compressed = evidence / (evidence + softness)   # 진한 밴드가 점수를 독점하지 않게 압축
    return ratio, w, h, evidence, valid, base, compressed, base / (base + softness)


def _best(prepared, refine):
    ratio, w, h, evidence, valid, base, compressed, floor = prepared
    best = None
    for factor in (1., 1.6, 2.6):
        mask = ((evidence >= factor * base) & valid).astype(np.uint8) * 255
        for quad in _candidates(mask, w, h, refine):
            result = _score(quad, compressed, floor, w, h)
            if result is not None and (best is None or result[0] > best[0]):
                best = (result[0], result[1], quad)
    return best


def find_gel_quad(img_rgb):
    """사진(np.ndarray, RGB)에서 젤 영역의 네 모서리를 찾는다.

    반환: 원본 좌표의 4점(np.ndarray (4,2), 순서 무관 — 호출부가 정렬) 또는,
    확실한 후보가 없을 때 None(사용자가 코너를 직접 지정). 이미 젤만 크게
    잘린 사진처럼 사각형이 증거 대부분을 설명하지 못하는 경우도 None이다."""
    prepared = _prepare(img_rgb)
    if prepared is None:
        return None
    best = _best(prepared, False)
    # 실제 젤은 거의 직사각형이고 염색 얼룩 때문에 가장자리가 들쭉날쭉하다. 직선 맞춤으로
    # 사다리꼴을 만들면 얼룩을 따라 휘기 쉬우므로, 직사각형보다 점수가 높을 때만 채택한다
    # (사진 30장 측정: 얼룩에 의한 변형은 -0.5~+0.7, 깨끗한 사다리꼴·기울어진 젤은 +0.9~+5).
    tilted = _best(prepared, True)
    if tilted is not None and (best is None or tilted[0] >= best[0] + _TRAPEZOID_MARGIN):
        best = tilted
    # 점수는 큰 것을 고르되, 고른 사각형이 증거의 절반도 못 담으면 자신 없는 결과다
    if best is None or best[0] < 4. or best[1] < .5:
        return None
    return best[2] / prepared[0]
