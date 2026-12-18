"""bandwagon.models

CurveModel(톤커브)과 Lane(레인/밴드 분석). scipy는 지연 로딩.

(BandWagon v1.1을 모듈로 분할한 것 — 동작은 원본과 동일.)
"""
import numpy as np
from .theme import LANE_PALETTE


class CurveModel:
    def __init__(self):
        self.points = [(0, 0), (255, 255)]
        self._lut = np.arange(256, dtype=np.uint8)

    def reset(self):
        self.points = [(0, 0), (255, 255)]
        self._lut = np.arange(256, dtype=np.uint8)

    def add_point(self, x, y):
        x, y = int(np.clip(x, 0, 255)), int(np.clip(y, 0, 255))
        for i, (px, _) in enumerate(self.points):
            if abs(px - x) <= 3:
                self.points[i] = (x, y)
                self._rebuild()
                return self._index_of(x)
        self.points.append((x, y))
        self._rebuild()
        return self._index_of(x)

    def move_point(self, idx, x, y):
        x, y = int(np.clip(x, 0, 255)), int(np.clip(y, 0, 255))
        old_x = self.points[idx][0]
        if idx == 0 and old_x == 0:
            x = 0
        elif idx == len(self.points) - 1 and old_x == 255:
            x = 255
        else:
            if idx > 0:
                x = max(x, self.points[idx - 1][0] + 1)
            if idx < len(self.points) - 1:
                x = min(x, self.points[idx + 1][0] - 1)
        self.points[idx] = (x, y)
        self._rebuild()
        return x

    def remove_point(self, idx):
        if len(self.points) <= 2:
            return
        if self.points[idx][0] in (0, 255):
            return
        self.points.pop(idx)
        self._rebuild()

    def lut(self):
        return self._lut

    def to_dict(self):
        return {"points": [[int(x), int(y)] for x, y in self.points]}

    @classmethod
    def from_dict(cls, d):
        m = cls()
        pts = d.get("points") or [(0, 0), (255, 255)]
        m.points = [(int(x), int(y)) for x, y in pts]
        m._rebuild()
        return m

    def _index_of(self, x):
        for i, (px, _) in enumerate(self.points):
            if px == x:
                return i
        return 0

    def _rebuild(self):
        self.points.sort(key=lambda p: p[0])
        xs = np.array([p[0] for p in self.points], float)
        ys = np.array([p[1] for p in self.points], float)
        xi = np.arange(256, dtype=float)
        if len(xs) <= 2:
            yi = np.interp(xi, xs, ys)
        else:
            try:
                from scipy.interpolate import PchipInterpolator
                yi = PchipInterpolator(xs, ys)(xi)
            except Exception:
                yi = np.interp(xi, xs, ys)
        self._lut = np.clip(np.round(yi), 0, 255).astype(np.uint8)




def band_prominence(sensitivity):
    """Map UI 1/50/100 to peak thresholds 100/11/1 (old UI 1/90/100)."""
    if sensitivity <= 50:
        return round(11 + (50 - sensitivity) * 89 / 49, 1)
    return round(11 - (sensitivity - 50) / 5, 3)


def project_band_sensitivity(params):
    if 'band_sensitivity' in params:
        return float(params['band_sensitivity'])
    old = int(params.get('prominence', 90))
    return round(1 + (old - 1) * 49 / 89, 2) if old <= 90 else 50 + (old - 90) * 5


class Lane:
    def __init__(self, idx, x1, x2):
        self.idx = idx
        self.x1, self.x2 = min(x1, x2), max(x1, x2)
        self.name = f"Lane {idx + 1}"
        self.kind = "sample"
        self.marker_mw = []
        self.marker_series = []
        self.excluded_peaks = []
        self.manual_bands = []
        self.covered_peaks = ()
        self.bsa_amount = 0.0
        self.bsa_concentration = None
        self.bsa_load = None
        self.quant_peak_y = None
        self.quant_load = None
        self.quant_dilution = None
        self.quant_group = ""
        self.analysis_key = None  # Runtime only; never serialize measured data.
        self.quant_traces = None
        self.peak_baseline = 'linear'
        self.profile = None
        self.peaks = None
        self.peak_area = None       # 밴드별 면적(강도 적분)
        self.peak_volume = None     # 밴드별 부피(면적×레인폭)
        self.peak_prom = None       # 밴드별 prominence
        self.peak_bounds = None     # 밴드별 (위경계_y, 아래경계_y) — 오버레이에 영역으로 표시
        self.n_smear = 0            # 이번 analyze()에서 smear로 판정돼 제외된 피크 수
        self.mw = []

    @property
    def color(self):
        return LANE_PALETTE[self.idx % len(LANE_PALETTE)]

    def mw_reference_y(self, index):
        """Use the band's upper boundary for both calibration and unknowns.

        Legacy/imported results without boundaries retain their peak coordinate.
        Display style (area/line) must never change the numerical reference.
        """
        peak = float(self.peaks[index])
        if self.peak_bounds is not None and index < len(self.peak_bounds):
            top, bottom = self.peak_bounds[index]
            if np.isfinite(top) and np.isfinite(bottom) and 0 <= top <= peak <= bottom:
                return float(top)
        return peak

    def to_dict(self):
        """프로젝트 저장용 — 분석 '입력'만 저장한다(검출 결과는 저장 안 함).
        불러온 뒤 run_analysis()를 다시 돌리면 같은 입력에서 100% 동일한
        결과가 나오므로 numpy 배열을 JSON에 끼워 넣을 필요가 없다."""
        return {
            "idx": self.idx, "x1": self.x1, "x2": self.x2,
            "name": self.name, "kind": self.kind,
            "marker_mw": list(self.marker_mw), "bsa_amount": self.bsa_amount,
            "marker_series": list(self.marker_series),
            "excluded_peaks": list(self.excluded_peaks),
            "manual_bands": [list(pair) for pair in self.manual_bands],
            "bsa_concentration": self.bsa_concentration, "bsa_load": self.bsa_load,
            "quant_peak_y": self.quant_peak_y,
            "quant_load": self.quant_load, "quant_dilution": self.quant_dilution,
            "quant_group": self.quant_group,
        }

    @classmethod
    def from_dict(cls, d):
        lane = cls(d["idx"], d["x1"], d["x2"])
        lane.name = d.get("name", lane.name)
        lane.kind = d.get("kind", "sample")
        if lane.kind not in ('sample', 'marker', 'bsa', 'hidden'): lane.kind = 'sample'
        lane.marker_mw = list(d.get("marker_mw", []))
        lane.marker_series = list(d.get("marker_series", []))
        lane.excluded_peaks = [int(y) for y in d.get('excluded_peaks', [])]
        lane.manual_bands = [(int(a), int(b)) for a, b in d.get('manual_bands', [])]
        lane.bsa_amount = float(d.get("bsa_amount", 0.0))
        for key in ('bsa_concentration', 'bsa_load', 'quant_peak_y', 'quant_load', 'quant_dilution'):
            setattr(lane, key, d.get(key))
        lane.quant_group = str(d.get('quant_group') or '')
        return lane

    def analyze(self, gray_orig, prominence, distance, threshold_pct=40,
                y_top=None, y_bot=None, smear_max_px=0, baseline='linear', integration=None,
                suppress_spots=False):
        """검출 좌표계의 그레이스케일에서 프로파일·밴드·임시 volume 계산.
        느리게 변하는 배경/넓은 번짐을 분리한 신호에서 피크와 경계를 찾고,
        편집이 있으면 호출자가 SourceQuantitation으로 원본 픽셀의
        적분값을 다시 계산한다. 피크와 경계/MW 좌표는 바꾸지 않는다.

        threshold_pct: 밴드 경계(=적분 범위) 기준 — '피크 높이에서 로컬
        배경을 뺀 순신호가 threshold_pct%로 떨어지는 지점'을 골짜기 범위
        안에서 찾아 경계로 쓴다(find_peaks의 left/right_bases를 그대로
        쓰면 촘촘한 밴드의 영역이 서로 이어져 보임). 값을 올리면 경계가
        좁아지고, 적분 범위 자체이므로 정량값도 같이 바뀐다.

        y_top/y_bot: 세로 분석 범위를 원본 이미지 행 인덱스로 제한
        (None=제한 없음). 웰·염료전선 등을 잘라낼 때 쓴다. self.profile은
        항상 원본 전체 높이로 계산해(오버레이·MW 회귀가 행 인덱스를 그대로
        쓰므로) find_peaks와 경계 탐색만 [y_top, y_bot] 안으로 제한한다.

        smear_max_px: 밴드 경계 폭(px) 상한선, 0=제한 없음(기본값). 넘는
        피크는 smear로 보아 결과에서 뺀다. 제외 개수는 self.n_smear."""
        strip = gray_orig[:, self.x1:self.x2 + 1].astype(float)
        width = strip.shape[1]                       # 레인 폭(px)
        self.profile = 255.0 - strip.mean(axis=1)    # 밴드가 어두울수록 높은 값
        self.quant_traces = None
        from .quantitation import band_baseline, integrate_peak, FIT_METHODS
        self.peak_baseline = baseline
        H = len(self.profile)
        y0 = 0 if y_top is None else int(np.clip(y_top, 0, H - 1))
        y1 = (H - 1) if y_bot is None else int(np.clip(y_bot, y0, H - 1))
        from scipy.signal import find_peaks
        from scipy.ndimage import gaussian_filter1d, grey_opening
        # Estimate the slowly changing background independently in the selected
        # range. Detect on net signal, but integrate the original intensities.
        # Opening removes broad plateaus without turning their edges into bands.
        section = self.profile[y0:y1 + 1]
        if suppress_spots:
            # Only the detector uses the transverse median, never integration.
            section = 255.0 - np.median(strip[y0:y1 + 1], axis=1)
        window = max(15, int(len(section) * .12) | 1)
        smooth = gaussian_filter1d(section, .7, mode='nearest')
        background = grey_opening(smooth, size=window, mode='nearest')
        prof = np.zeros(H, dtype=float)
        prof[y0:y1 + 1] = np.maximum(smooth - background, 0)
        peaks_local, props = find_peaks(prof[y0:y1 + 1], prominence=prominence, distance=distance)
        peaks = peaks_local + y0                      # 원본 이미지 행 좌표로 환산
        self.peak_prom = props.get("prominences", np.zeros(len(peaks)))

        # 밴드 volume: 피크 좌우 경계 사이를 적분하고 국소 배경을 차감
        peak_area = np.zeros(len(peaks))        # 평균 강도(높이) 기준
        peak_volume = np.zeros(len(peaks))      # 면적×폭 = 부피
        peak_bounds = []                         # 밴드별 (위_y, 아래_y) 경계
        lb = props.get("left_bases", np.zeros(len(peaks_local), int)) + y0
        rb = props.get("right_bases", np.zeros(len(peaks_local), int)) + y0
        thr = max(0.0, min(99.0, float(threshold_pct))) / 100.0
        # 인접 피크 사이 골(최저점)을 경계 한계로 삼는다 — find_peaks의
        # left/right_bases는 더 먼 골까지 뻗어 옆 밴드 박스와 겹쳐 보일 수
        # 있는데, 양옆 골 안쪽으로 가두면 절대 안 겹친다(맞닿을 뿐). 양 끝
        # 피크는 [y0, y1]로도 같이 가둬 범위 밖으로 새지 않게 한다.
        valleys = []
        for j in range(len(peaks) - 1):
            a, b = int(peaks[j]), int(peaks[j + 1])
            valleys.append(a + int(np.argmin(prof[a:b + 1])))
        for i, py in enumerate(peaks):
            lo_lim = max(valleys[i - 1] if i > 0 else y0, y0)
            hi_lim = min(valleys[i] if i < len(peaks) - 1 else y1, y1)
            l0 = max(int(lb[i]), lo_lim); r0 = min(int(rb[i]), hi_lim)
            if r0 <= l0:
                l0, r0 = max(lo_lim, py - 5), min(hi_lim, py + 5)
            # [l0, r0] 안에서 순신호가 thr 이하로 떨어지는 가장 가까운
            # 지점을 좌우로 찾는다(못 찾으면 골짜기 끝까지 그대로).
            local_base = min(prof[l0], prof[r0])
            peak_h = max(prof[py] - local_base, 1e-9)
            target = local_base + peak_h * thr
            l = l0
            for x in range(py, l0 - 1, -1):
                if prof[x] <= target:
                    l = x; break
            r = r0
            for x in range(py, r0 + 1):
                if prof[x] <= target:
                    r = x; break
            peak_bounds.append((l, r))

        # smear(폭 넓게 퍼진 피크) 자동 제외. smear_max_px=0(기본값)이면
        # 제외 없음(기존 동작과 동일). 경계 폭(l~r)이 이 값을 넘는지만
        # 보는 절대 길이 제한이라 결과를 예측하기 쉽다.
        self.n_smear = 0
        smear_max_px = max(0, int(smear_max_px))
        if len(peaks) > 0 and smear_max_px > 0:
            bound_w = np.array([(r - l) for (l, r) in peak_bounds], dtype=int)
            keep = bound_w <= smear_max_px
            self.n_smear = int(keep.size - int(keep.sum()))
            if self.n_smear > 0:
                peaks = peaks[keep]
                self.peak_prom = self.peak_prom[keep]
                peak_area = peak_area[keep]
                peak_volume = peak_volume[keep]
                peak_bounds = [b for b, k in zip(peak_bounds, keep) if k]

        # Keep the automatic peaks covered by a manual interval so moving it
        # does not reveal a duplicate at the old position.
        self.covered_peaks = tuple(int(p) for p in peaks
                                   if any(a <= p <= b for a,b in self.manual_bands))
        if self.excluded_peaks or self.manual_bands:
            # Manual intervals take precedence; never integrate a pixel twice.
            bands = []
            for a, b in sorted(self.manual_bands):
                if y0 <= a < b <= y1 and (not bands or a > bands[-1][1][1]):
                    center = (a + b) // 2
                    bands.append((center, (a, b), prof[center]))
            manual = tuple(bands)
            for p, (a, b), strength in zip(peaks, peak_bounds, self.peak_prom):
                if any(a <= y <= b and abs(y - p) <= 2 for y in self.excluded_peaks):
                    continue
                for _, (top, bottom), _ in manual:
                    if p < top:
                        b = min(b, top - 1)
                    elif p > bottom:
                        a = max(a, bottom + 1)
                    else:
                        break
                else:
                    if a < b:
                        bands.append((p, (a, b), strength))
            bands.sort()
            peaks = np.array([p for p, _, _ in bands], dtype=int)
            peak_bounds = [bounds for _, bounds, _ in bands]
            self.peak_prom = np.array([v for _, _, v in bands])
            peak_area = np.zeros(len(bands))
            peak_volume = np.zeros(len(bands))

        self.peaks = peaks
        self.peak_bounds = peak_bounds
        if integration and integration.method in FIT_METHODS:
            self.quant_traces = [{} for _ in peaks]
        for i, ((l, r), py) in enumerate(zip(peak_bounds, peaks)):
            seg = self.profile[l:r+1]
            base = band_baseline(seg, baseline)
            trace = self.quant_traces[i] if self.quant_traces is not None else None
            if trace is not None:
                trace.update(signal=seg, baseline=base, populated=np.ones(len(seg), dtype=bool))
            peak_area[i] = integrate_peak(seg, base, integration, peak=int(py)-l, trace=trace)
            peak_volume[i] = peak_area[i]*width
        self.peak_area = peak_area
        self.peak_volume = peak_volume
        self.mw = []
