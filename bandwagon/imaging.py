"""bandwagon.imaging

이미지 변환/분석 보조: PIL<->QPixmap, 다운스케일, 분석 오버레이,
워프/블렌드/UV-only, 곡률보정, 그리고 되돌리기 재생 엔진이 쓰는
apply_edit_op(). 무거운 cv2/scipy는 함수 안에서 지연 로딩.

(BandWagon v1.1을 모듈로 분할한 것 — 동작은 원본과 동일.)
"""
import io
import math
import os
import struct
import time
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont
from PyQt5.QtCore import QByteArray, QMimeData
from PyQt5.QtGui import QImage, QPixmap


def suppress_lane_bubbles(gray, count):
    """Repair thin dark rings in a detection-only copy. Never fill the disk."""
    import cv2
    h, w = gray.shape
    scale = min(1., 1280 / max(h, w))
    pitch = w * scale / count
    if pitch < 8 or min(h, w) * scale < 12 or gray.dtype != np.uint8:
        return gray
    small = (gray if scale == 1 else
             cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA))
    # Find thin dark strokes independently of lane sensitivity, so increasing
    # sensitivity cannot promote the same bubble back into a lane.
    radius = int(np.clip(round(.09 * pitch), 2, 20))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1, 2*radius+1))
    dark = cv2.morphologyEx(small, cv2.MORPH_BLACKHAT, kernel)
    mask = np.zeros_like(small)
    for threshold in (6, 18):
        strokes = (dark >= threshold).astype(np.uint8)
        contours, _ = cv2.findContours(strokes, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, dx, dy = cv2.boundingRect(contour)
            if not (max(10, .15*pitch) <= dx <= 1.6*pitch and .8 <= dy/dx <= 1.25):
                continue
            if cv2.contourArea(contour) < .62*dx*dy:
                continue
            # Require a hollow centre and dark support around the circumference,
            # not just the rounded end of a wide band.
            cx, cy = x+(dx-1)/2, y+(dy-1)/2
            rx, ry = dx/2, dy/2
            pad = max(3, round(.25*rx))
            roi = np.s_[max(0,y-pad):y+dy+pad, max(0,x-pad):x+dx+pad]
            yy, xx = np.ogrid[roi[0].start:min(small.shape[0],y+dy+pad),
                              roi[1].start:min(small.shape[1],x+dx+pad)]
            u, v = (xx-cx)/rx, (yy-cy)/ry
            distance = np.hypot(u, v)
            ink = strokes[roi].astype(bool)
            if ink[distance < .65].mean() > .50:
                continue
            rim = ink & (distance >= .72) & (distance <= 1.28)
            angles = np.arctan2(v, u)[rim]
            coverage = np.histogram(angles, bins=24, range=(-np.pi, np.pi))[0]
            if np.count_nonzero(coverage) >= 21:
                mask[roi][rim] = 255
    if not mask.any():
        return gray
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
    cleaned = cv2.inpaint(small, mask, 3, cv2.INPAINT_NS)
    if scale == 1:
        return cleaned
    # Only transfer repaired pixels; do not blur the rest of the full image.
    result = gray.copy()
    for x, y, dx, dy in map(cv2.boundingRect, cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]):
        src = np.s_[y:y+dy, x:x+dx]
        dst = result[round(y/scale):round((y+dy)/scale), round(x/scale):round((x+dx)/scale)]
        size = dst.shape[::-1]
        np.copyto(dst, cv2.resize(cleaned[src], size),
                  where=cv2.resize(mask[src], size, interpolation=cv2.INTER_NEAREST) != 0)
    return result


def _sample_lane_grid(gray, count, yrange=None, sensitivity=50):
    """Validate sensitivity and subsample gray within yrange for lane analysis."""
    sensitivity = float(sensitivity)
    if not np.isfinite(sensitivity) or not 1 <= sensitivity <= 100:
        raise ValueError('Lane sensitivity must be between 1 and 100')
    height, width = gray.shape
    top, bottom = (0, height) if yrange is None else yrange
    top = max(0, min(height - 1, int(top)))
    bottom = max(top + 1, min(height, int(bottom)))
    xs = np.linspace(0, width - 1, min(width, 2048)).astype(int)
    ys = np.linspace(top, bottom - 1, min(bottom - top, 512)).astype(int)
    sampled = np.asarray(gray[np.ix_(ys, xs)], dtype=np.float32)
    pitch = len(xs) / max(1, count)
    # Reject sub-gray-level noise; retain faint bands alongside strong lanes.
    noise_floor = .5 * 2 ** ((50 - sensitivity) / 25)
    return sampled, xs, pitch, noise_floor


def lane_boundary_signal(gray, count, yrange=None, sensitivity=50):
    """Bounded, background-corrected column evidence for dark-band lanes.

    Rows are normalized independently so a saturated band or illumination
    gradient cannot dominate the entire gel. Return evidence at sampled x's.
    """
    from scipy.ndimage import gaussian_filter1d
    sampled, xs, pitch, noise_floor = _sample_lane_grid(gray, count, yrange, sensitivity)
    width = gray.shape[1]
    background_scale = .65 * 2 ** ((50 - sensitivity) / 100)
    background = gaussian_filter1d(sampled, max(2, pitch * background_scale), axis=1, mode="reflect")
    residual = np.maximum(background - sampled - noise_floor, 0)
    scale = np.maximum(np.percentile(residual, 90, axis=1), 2)
    evidence = np.sqrt(np.minimum(residual / scale[:, None], 1))
    smooth_scale = .025 * 2 ** ((50 - sensitivity) / 50)
    signal = gaussian_filter1d(evidence.mean(axis=0), max(.6, pitch * smooth_scale), mode="nearest")
    return np.interp(np.arange(width), xs, signal)


def lane_band_residual(gray, count, yrange=None, sensitivity=50):
    """2D horizontal-background-corrected dark-band residual for lane width fitting."""
    from scipy.ndimage import gaussian_filter, gaussian_filter1d, grey_closing
    sampled, xs, pitch, noise_floor = _sample_lane_grid(gray, count, yrange, sensitivity)
    denoised = gaussian_filter(sampled, sigma=(0.8, 0.8), mode="reflect")
    # Cap bright specular glare above each row's gel background so grey_closing
    # cannot treat white reflections as background and invent dark margins.
    row_cap = np.percentile(denoised, 85, axis=1, keepdims=True) + 8.0
    capped = np.minimum(denoised, row_cap)
    win = max(5, int(round(pitch * 1.4)) | 1)
    background = gaussian_filter1d(
        grey_closing(capped, size=(1, win), mode="reflect"),
        max(1.0, pitch * 0.15),
        axis=1,
        mode="reflect",
    )
    residual = np.maximum(background - capped - noise_floor, 0)
    return residual, xs


def lane_comb_signal(gray, count, yrange=None, sensitivity=50, *, residual_xs=None):
    """Glare-safe, vertical-shadow-free 1D lane presence signal for comb alignment."""
    from scipy.ndimage import gaussian_filter1d
    residual, xs = (lane_band_residual(gray, count, yrange=yrange, sensitivity=sensitivity)
                    if residual_xs is None else residual_xs)
    # Remove each column's vertical floor to suppress cassette shadows, borders,
    # and closing baseline bias while preserving intermittent band rows.
    col_floor = np.percentile(residual, 20, axis=0, keepdims=True)
    band_res = np.maximum(residual - col_floor, 0)
    pos = band_res[band_res > 1.0]
    knee = max(8.0, float(np.percentile(pos, 70)) if pos.size else 8.0)
    evidence = band_res / (band_res + knee)
    col_sig = 0.4 * evidence.mean(axis=0) + 0.6 * np.percentile(evidence, 90, axis=0)
    col_sig = np.maximum(col_sig - np.percentile(col_sig, 5), 0)
    pitch = len(xs) / max(1, count)
    sig = gaussian_filter1d(col_sig, max(0.8, pitch * 0.04), mode="nearest")
    return np.interp(np.arange(gray.shape[1]), xs, sig)


def image_histogram(image, channel):
    counts = np.zeros(256, dtype=np.int64)
    for top in range(0, image.height, 128):
        block = np.asarray(image.crop((0, top, image.width, min(top+128, image.height))))
        if channel == 'RGB':
            # Same floor((r+g+b)/3), without reducing millions of short rows.
            values = block[:,:,0].astype(np.uint16)
            values += block[:,:,1]
            values += block[:,:,2]
            values //= 3
        else:
            values = block[:,:,('Red','Green','Blue').index(channel)]
        counts += np.bincount(values.ravel(), minlength=256)
    return counts / max(1, counts.max())


def pil_to_qimage(img):
    """PIL 이미지를 알파 채널 손실 없이 독립적인 QImage로 변환한다."""
    img = img.convert("RGBA")
    data = img.tobytes("raw", "RGBA")
    result = QImage(data, img.width, img.height, QImage.Format_RGBA8888).copy()
    if result.isNull():
        raise MemoryError("Unable to allocate display image")
    return result


def pil_to_pixmap(img):
    if img.mode == 'RGB':
        # Qt converts RGB888 into the native pixmap format before data expires.
        data = img.tobytes()
        result = QPixmap.fromImage(QImage(data, img.width, img.height, img.width*3, QImage.Format_RGB888))
    else:
        result = QPixmap.fromImage(pil_to_qimage(img))
    if result.isNull():
        raise MemoryError("Unable to allocate display pixmap")
    return result


def pil_to_clipboard_mime(img):
    """투명도를 보존하는 이미지 클립보드 MIME 데이터를 만든다.

    QPixmap만 클립보드에 넣으면 Windows의 비트맵 변환 과정에서 알파가
    1비트 마스크로 축소되거나 사라질 수 있다. RGBA QImage와 무손실 PNG를
    함께 제공하고, Windows에서는 여러 그래픽 앱이 사용하는 네이티브
    ``PNG`` 클립보드 포맷도 추가한다.
    """
    rgba = img.convert("RGBA")
    png_buffer = io.BytesIO()
    rgba.save(png_buffer, format="PNG")
    png_data = QByteArray(png_buffer.getvalue())

    mime = QMimeData()
    mime.setData("image/png", png_data)
    if os.name == "nt":
        mime.setData('application/x-qt-windows-mime;value="PNG"', png_data)
    mime.setImageData(pil_to_qimage(rgba))
    return mime


def _rgba_to_dibv5(img):
    """PIL 이미지를 알파 마스크가 포함된 Windows CF_DIBV5 바이트로 만든다."""
    rgba = img.convert("RGBA")
    width, height = rgba.size
    pixels = rgba.tobytes("raw", "BGRA")

    # BITMAPV5HEADER(124 bytes). 음수 높이는 픽셀을 위에서 아래 순서로
    # 저장한다는 뜻이다. BI_BITFIELDS와 bV5AlphaMask를 함께 명시해야
    # 받는 프로그램이 네 번째 채널을 패딩이 아닌 실제 알파로 해석한다.
    header = struct.pack(
        "<IiiHHIIii" "IIIIIII" "iiiiiiiii" "IIIIIII",
        124, width, -height, 1, 32, 3, len(pixels), 0, 0,
        0, 0,
        0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000,
        0x73524742,  # LCS_sRGB
        *([0] * 9),  # CIEXYZTRIPLE
        0, 0, 0,
        4,           # LCS_GM_IMAGES
        0, 0, 0,
    )
    return header + pixels


def _rgb_to_dib(img):
    """24-bit, padded BI_RGB fallback for apps that cannot read PNG or DIBV5."""
    rgba = img.convert('RGBA')
    rgb = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba).convert('RGB')
    stride = (rgb.width*3 + 3) & ~3
    pixels = rgb.tobytes('raw', 'BGR', stride, -1)
    return struct.pack('<IiiHHIIiiII', 40, rgb.width, rgb.height, 1, 24,
                       0, len(pixels), 0, 0, 0, 0) + pixels


def _set_windows_clipboard_image(img, owner):
    """CF_DIBV5와 PNG를 Windows 시스템 클립보드에 직접 넣는다."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT

    def _alloc(data):
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        if not handle:
            raise OSError(ctypes.get_last_error(), "GlobalAlloc failed")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            kernel32.GlobalFree(handle)
            raise OSError(ctypes.get_last_error(), "GlobalLock failed")
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        return handle

    rgba = img.convert("RGBA")
    dib_data = _rgba_to_dibv5(rgba)
    png_buffer = io.BytesIO()
    rgba.save(png_buffer, format="PNG")

    dibv5_handle = None
    dib_handle = None
    png_handle = None
    opened = False
    try:
        dibv5_handle = _alloc(dib_data)
        dib_handle = _alloc(_rgb_to_dib(rgba))
        png_handle = _alloc(png_buffer.getvalue())

        for _ in range(10):
            if user32.OpenClipboard(owner):
                opened = True
                break
            time.sleep(0.01)
        if not opened:
            raise OSError(ctypes.get_last_error(), "OpenClipboard failed")
        if not user32.EmptyClipboard():
            raise OSError(ctypes.get_last_error(), "EmptyClipboard failed")

        # CF_DIBV5(17)는 알파 마스크를 이해하는 Windows 표준 포맷이다.
        if not user32.SetClipboardData(17, dibv5_handle):
            raise OSError(ctypes.get_last_error(), "SetClipboardData(CF_DIBV5) failed")
        dibv5_handle = None  # 성공하면 메모리 소유권이 시스템으로 넘어간다.

        # CF_DIB consumers get a standards-compatible RGB bitmap, not a V5
        # header with alpha they may misread. PNG and DIBV5 retain transparency.
        if not user32.SetClipboardData(8, dib_handle):
            raise OSError(ctypes.get_last_error(), "SetClipboardData(CF_DIB) failed")
        dib_handle = None

        png_format = user32.RegisterClipboardFormatW("PNG")
        if not png_format or not user32.SetClipboardData(png_format, png_handle):
            raise OSError(ctypes.get_last_error(), "SetClipboardData(PNG) failed")
        png_handle = None
    finally:
        if opened:
            user32.CloseClipboard()
        if dibv5_handle:
            kernel32.GlobalFree(dibv5_handle)
        if dib_handle:
            kernel32.GlobalFree(dib_handle)
        if png_handle:
            kernel32.GlobalFree(png_handle)


def copy_pil_image_to_clipboard(img, clipboard):
    """플랫폼에 맞는 방식으로 PIL 이미지를 시스템 클립보드에 복사한다."""
    if os.name == "nt":
        from PyQt5.QtWidgets import QApplication
        window = QApplication.activeWindow()
        if window is not None:
            try:
                _set_windows_clipboard_image(img, int(window.winId()))
                return
            except OSError:
                pass
    clipboard.setMimeData(pil_to_clipboard_mime(img))


@lru_cache(maxsize=192)
def _export_font(size, wide=False):
    names = ['DejaVuSans-Bold.ttf', 'Arial.ttf']
    if os.name == 'nt':
        directory = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
        windows = [os.path.join(directory, name) for name in ('malgunbd.ttf', 'arialbd.ttf')]
        names = windows + names if wide else names + windows
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def downscale_for_preview(img, canvas_w, canvas_h, margin=1.5):
    """드래그 중인 라이브 미리보기 전용 — 무거운 연산(cv2 워프/remap) 앞에서
    캔버스 크기에 맞춰 미리 줄여 연산량을 캔버스 크기에 비례하게 만든다.
    margin(기본 1.5배)만큼 여유 있게 키워 줌인 시 또렷함이 바로 깨지지
    않게 한다. 원본이 이미 더 작으면 그대로 반환. canvas_w/h가 0 이하면
    (레이아웃 전 등) 안전하게 원본을 그대로 반환한다.

    반환: (축소된 PIL Image, scale) — scale은 원본→축소 좌표 배율(0~1)."""
    if canvas_w <= 0 or canvas_h <= 0:
        return img, 1.0
    target_w = max(1, int(canvas_w * margin))
    target_h = max(1, int(canvas_h * margin))
    w, h = img.size
    if w <= target_w and h <= target_h:
        return img, 1.0
    scale = min(target_w / w, target_h / h)
    new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
    return img.resize(new_size, Image.BILINEAR), scale


# ═══════════════════════════════════════════════════════════════════
#  커브 모델 (디스플레이 전용 LUT)
# ═══════════════════════════════════════════════════════════════════


def render_analysis_overlay(base_img, lanes, band_style="area", transparent_bg=False,
                            show_mw=True, marker_and_border_only=False,
                            show_border=True, show_marker_mw=True, show_annotation=True,
                            show_bands=True, mw_marker_only=False, text_opacity=100,
                            graphic_opacity=100, image_opacity=100, font_scale=1.0,
                            show_lane_mw=None, vertical_names=False, text_scale=1.0,
                            preview_base=None):
    """base_img 위에 레인 경계·검출 밴드·MW 라벨을 그려 합성한 새 이미지를
    반환한다(화면 캡처가 아니라 원본 좌표 기준으로 직접 그림 — 저장 해상도가
    화면 크기에 좌우되지 않음).

    레인 이름은 원본 이미지 위에 겹쳐 그리지 않고, 그 높이만큼 캔버스를
    위로 늘려 만든 별도 띠(header)에 그린다 — 화면 캔버스(GelView)는 줌/팬/
    좌표변환이 걸려있어 이미지를 겹치지 않게 밀어내는 정도로만 처리하지만,
    내보내기는 고정 해상도라 아예 겹칠 일이 없게 만들 수 있다.

    band_style: "area"(경계 영역, 반투명 박스) 또는 "line"(피크 위치 한 줄).

    transparent_bg=True면 base_img의 픽셀은 안 쓰고(크기만 참조) 완전
    투명한 RGBA 캔버스 위에 오버레이만 그려서 반환한다 — 다른 배경 위에
    겹쳐 쓰거나 발표 자료에 붙여 넣기 좋은 "오버레이만 복사/저장" 용도.
    marker_and_border_only=True면 헤더·이름·일반 레인 밴드를 빼고 모든
    레인 테두리와 마커 레인의 밴드·MW 숫자만 그린다.

    3-패스로 그린다: 레인 박스/밴드선 → 레인 이름(헤더) → MW 라벨. 밴드보다
    레인 박스를 먼저 그려야 다음 레인 박스가 이전 레인 글자를 안 덮는다."""
    W, H = base_img.size
    lanes = [lane for lane in lanes if lane.kind != 'hidden']
    type_scale = max(.01, font_scale * text_scale)
    def px(value):
        return max(1, round(value * font_scale))
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    def _font_to_fit(text, max_width, base_size=14, min_size=7):
        """텍스트가 max_width(px) 안에 들어가는 가장 큰 폰트 크기를 찾는다.
        레인 폭이 좁아 제목이 옆 레인을 침범하는 가독성 문제를 막기 위함."""
        base_size = max(1, round(base_size * type_scale))
        min_size = max(1, round(min_size * type_scale))
        size = base_size
        wide = any(ord(ch) >= 0x3000 for ch in text)
        while True:
            f = _export_font(size, wide)
            bbox = measure.textbbox((0, 0), text, font=f)
            w = bbox[2] - bbox[0]
            if w <= max_width or size <= min_size:
                return f, w
            size -= 1

    def _wrap_lines(text, font, max_width, max_lines=3):
        """단어 단위로 줄바꿈해 최대 max_lines줄까지만 반환한다(그 이상은
        잘림) — 레인 이름이 길어도 헤더 높이가 무한정 늘어나지 않게."""
        words = text.split(" ")
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            bbox = measure.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
                if len(lines) >= max_lines:
                    return lines[:max_lines]
        if cur:
            lines.append(cur)
        return lines[:max_lines]

    # ── 헤더 높이 계산: 모든 레인 이름 중 가장 많이 줄바꿈된 것 기준 ──
    lane_labels = []  # (lane, lines, font, line_h)
    header_h = 0 if marker_and_border_only or not show_annotation else round(16 * font_scale)
    for lane in ([] if marker_and_border_only or not show_annotation else lanes):
        label = lane.name
        if lane.kind == "marker": label += " [M]"
        elif lane.kind == "bsa": label += " [BSA]"
        lane_w = max(1, lane.x2 - lane.x1)
        if vertical_names:
            font, _ = _font_to_fit(label, W, base_size=14)
            bbox = measure.textbbox((0, 0), label, font=font)
            lane_labels.append((lane, [label], font, font.size + px(3)))
            header_h = max(header_h, bbox[2]-bbox[0]+px(8))
            continue
        font, _ = _font_to_fit(label, lane_w - px(8))
        lines = _wrap_lines(label, font, lane_w - px(8))
        line_h = font.size + px(3)
        lane_labels.append((lane, lines, font, line_h))
        header_h = max(header_h, line_h * len(lines) + px(6))
    if not lane_labels:
        header_h = 0

    # ── 헤더만큼 위로 늘린 새 캔버스를 만든다 ──
    # transparent_bg=False: 원본 사진을 헤더 아래에 붙여넣는다.
    # transparent_bg=True: 사진은 안 쓰고 완전 투명(RGBA 알파=0) 캔버스로
    # 시작 — 이후 그리는 것(레인 박스/밴드/글자)만 불투명하게 남는다.
    if preview_base is None:
        out_w, out_h = W, H
        sx = sy = 1.0
        out_header_h = header_h
    else:
        out_w, out_h = preview_base.size
        sx = out_w / W
        sy = out_h / H
        out_header_h = max(1, round(header_h * sy)) if header_h > 0 else 0

    img = Image.new("RGBA", (out_w, out_h + out_header_h), (0, 0, 0, 0))
    if not transparent_bg:
        photo = (preview_base if preview_base is not None else base_img).convert("RGBA")
        photo.putalpha(photo.getchannel("A").point(
            lambda a: round(a * max(0, min(100, image_opacity)) / 100)))
        img.paste(photo, (0, out_header_h))
        del photo

    def _col(rgb):
        """레인 색(RGB 3튜플)에, 투명 배경 모드면 완전 불투명 알파를 붙여
        반환한다 — RGBA 캔버스에 그릴 땐 알파를 명시해야 확실히 불투명하게
        나온다."""
        return rgb + (255,)

    # ── 1패스: 레인 박스 + 밴드 표시(이미지 영역 — header_h만큼 아래로 오프셋) ──
    # band_style="area": 위경계~아래경계 영역을 반투명 박스로 — '여기서부터
    # 여기까지를 한 밴드로 본다(=적분 범위)'가 한눈에 들어온다.
    # band_style="line": 피크 위치에 한 줄만 — 밴드가 촘촘해 영역들이 서로
    # 겹쳐 보일 때 더 깔끔하게 보고 싶은 경우를 위한 대안.
    # RGBA 오버레이를 따로 그려 알파 블렌딩한 뒤 합성한다(PIL의 기본 Draw는
    # 알파 블렌딩을 지원하지 않음).
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    line_w = px(2) if preview_base is None else max(1, round(px(2) * min(sx, sy)))
    for lane in lanes:
        col = (lane.color.red(), lane.color.green(), lane.color.blue())
        if preview_base is None:
            rx1, rx2 = lane.x1, lane.x2
            y_offset = header_h
            img_bottom = header_h + H - 1
            map_y = lambda y: int(y) + y_offset
        else:
            rx1 = max(0, min(out_w - 1, round(lane.x1 * sx)))
            rx2 = max(rx1, min(out_w - 1, round(lane.x2 * sx)))
            y_offset = out_header_h
            img_bottom = out_header_h + out_h - 1
            map_y = lambda y: y_offset + max(0, min(out_h - 1, round(y * sy)))
        if show_border:
            odraw.rectangle([rx1, y_offset, rx2, img_bottom], outline=_col(col), width=line_w)
        if show_bands and lane.peaks is not None and (not marker_and_border_only or lane.kind == "marker"):
            if band_style == "line":
                for py in lane.peaks:
                    py_out = map_y(py)
                    odraw.line([(rx1, py_out), (rx2, py_out)], fill=col + (255,), width=line_w)
            else:
                bounds = lane.peak_bounds if lane.peak_bounds else [
                    (max(0, int(py) - 5), min(H - 1, int(py) + 5)) for py in lane.peaks]
                for (top, bot) in bounds:
                    top_out, bot_out = map_y(top), map_y(bot)
                    # 영역을 옅은 반투명 채우기로, 위/아래 경계는 또렷한 선으로
                    odraw.rectangle([rx1, top_out, rx2, bot_out], fill=col + (55,))
                    odraw.line([(rx1, top_out), (rx2, top_out)], fill=col + (255,), width=line_w)
                    odraw.line([(rx1, bot_out), (rx2, bot_out)], fill=col + (255,), width=line_w)
    overlay.putalpha(overlay.getchannel("A").point(
        lambda a: round(a * max(0, min(100, graphic_opacity)) / 100)))
    img = Image.alpha_composite(img, overlay)
    del overlay, odraw
    text_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)

    def _draw_lane_headers(target_layer, target_draw):
        for lane, lines, font, line_h in lane_labels:
            col = (lane.color.red(), lane.color.green(), lane.color.blue())
            if vertical_names:
                bbox = target_draw.textbbox((0, 0), lines[0], font=font)
                tile = Image.new('RGBA', (max(1,bbox[2]-bbox[0]+px(4)), max(1,bbox[3]-bbox[1]+px(4))), (0,0,0,0))
                ImageDraw.Draw(tile).text((px(2)-bbox[0], px(2)-bbox[1]), lines[0], font=font, fill=_col(col))
                tile = tile.transpose(Image.Transpose.ROTATE_270)
                target_layer.alpha_composite(tile, (max(0, int((lane.x1+lane.x2-tile.width)/2)), px(2)))
                continue
            for i, line in enumerate(lines):
                bbox = target_draw.textbbox((0, 0), line, font=font)
                line_w_px = bbox[2] - bbox[0]
                target_draw.text((lane.x1 + (lane.x2 - lane.x1 - line_w_px) / 2, px(3) + i * line_h),
                                 line, fill=_col(col), font=font)

    # ── 2패스: 레인 이름 — 헤더 띠 안에만 그려 이미지와 절대 안 겹친다 ──
    if preview_base is None:
        _draw_lane_headers(text_layer, draw)
    elif lane_labels:
        header_canvas_h = header_h
        if not vertical_names:
            for _, lines, font, line_h in lane_labels:
                for i, line in enumerate(lines):
                    bbox = measure.textbbox((0, 0), line, font=font)
                    header_canvas_h = max(header_canvas_h, px(3) + i * line_h + bbox[3] + 1)
            header_canvas_h = min(H + header_h, header_canvas_h)
        header_layer = Image.new("RGBA", (W, max(1, header_canvas_h)), (0, 0, 0, 0))
        _draw_lane_headers(header_layer, ImageDraw.Draw(header_layer))
        scaled_header = header_layer.resize(
            (out_w, max(1, round(header_canvas_h * sy))), Image.Resampling.LANCZOS)
        text_layer.alpha_composite(scaled_header, (0, 0))
        del header_layer, scaled_header

    # ── 3패스: MW 값 — 이미지 영역 안(header_h만큼 오프셋)에 그린다 ──
    for lane in lanes:
        if not show_mw or ((marker_and_border_only or mw_marker_only) and lane.kind != "marker"):
            continue
        enabled = show_marker_mw if lane.kind == 'marker' or show_lane_mw is None else show_lane_mw
        if not enabled:
            continue
        if lane.peaks is None:
            continue
        lane_w = max(1, lane.x2 - lane.x1)
        bounds = lane.peak_bounds if lane.peak_bounds else None
        last_bottom = header_h
        for j, py in enumerate(lane.peaks):
            py = int(py) + header_h
            if band_style == "line" or not bounds:
                top = py                    # 선 모드: 그 줄 바로 위
            else:
                top = bounds[j][0] + header_h  # 영역 모드: 경계 위쪽 기준
            if (not marker_and_border_only or lane.kind == "marker") and j < len(lane.mw) \
                    and lane.mw[j] is not None and lane.mw[j] > 0:
                txt = f"{lane.mw[j]:.1f}"
                font_small, _ = _font_to_fit(txt, max(1, lane_w-px(3)), base_size=11, min_size=3)
                # 밴드 영역 위(상단 경계선보다 살짝 위)에 투명 배경으로, 흰 글자+검은
                # 외곽선을 입혀 어떤 배경색(밴드의 진한 파란색 등) 위에서도 또렷하게
                # 보이게 함. 옆으로 빼지 않으므로 인접 레인과 안 겹친다.
                bbox = measure.textbbox((0, 0), txt, font=font_small)
                tw = bbox[2] - bbox[0]
                tx = lane.x1 + (lane_w - tw) / 2  # 레인 폭 중앙에 배치
                ty = max(top - bbox[3] - px(2), last_bottom-bbox[1])
                last_bottom = ty + bbox[3] + px(2)
                stroke_w = max(1, round(font_small.size/8))
                if preview_base is None:
                    draw.text((tx, ty), txt, font=font_small,
                              fill=_col((255, 255, 255)), stroke_width=stroke_w, stroke_fill=_col((0, 0, 0)))
                else:
                    sbbox = measure.textbbox((0, 0), txt, font=font_small, stroke_width=stroke_w)
                    x0 = math.floor(tx + sbbox[0]) - 1
                    y0 = math.floor(ty + sbbox[1]) - 1
                    x1 = math.ceil(tx + sbbox[2]) + 1
                    y1 = math.ceil(ty + sbbox[3]) + 1
                    tile = Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0)), (0, 0, 0, 0))
                    ImageDraw.Draw(tile).text((tx - x0, ty - y0), txt, font=font_small,
                                              fill=_col((255, 255, 255)), stroke_width=stroke_w,
                                              stroke_fill=_col((0, 0, 0)))
                    scaled_tile = tile.resize(
                        (max(1, round((x1 - x0) * sx)), max(1, round((y1 - y0) * sy))),
                        Image.Resampling.LANCZOS)
                    dx = round(x0 * sx)
                    dy = out_header_h + round((y0 - header_h) * sy)
                    sx0, sy0 = max(0, -dx), max(0, -dy)
                    dst_x, dst_y = max(0, dx), max(0, dy)
                    if dst_x < text_layer.width and dst_y < text_layer.height and sx0 < scaled_tile.width and sy0 < scaled_tile.height:
                        text_layer.alpha_composite(scaled_tile, (dst_x, dst_y), (sx0, sy0, scaled_tile.width, scaled_tile.height))
    text_layer.putalpha(text_layer.getchannel("A").point(
        lambda a: round(a * max(0, min(100, text_opacity)) / 100)))
    return Image.alpha_composite(img, text_layer)


# ═══════════════════════════════════════════════════════════════════
#  젤 영역 자동 인식 (펴기 탭의 '자동 인식' 버튼)
# ═══════════════════════════════════════════════════════════════════
# 구현은 gel_detect.py에 있다. 호출부(geometry.py)와 테스트가 쓰는 이름을 유지한다.
from .gel_detect import find_gel_quad  # noqa: E402,F401


# ═══════════════════════════════════════════════════════════════════
#  웨스턴 블롯 합성 (가시광 사진 + UV 사진 정합)
# ═══════════════════════════════════════════════════════════════════
# 가시광이 기준(고정), UV가 변형 대상. UV 위에서 찍은 4개 코너를 가시광
# 캔버스 전체에 퍼스펙티브 변환으로 맞춘다. 화면/저장용은 둘을 섞은 블렌드,
# 실제 밴드 검출(analyze())엔 UV 단독 그레이스케일을 쓴다 — 가시광의 밝은
# 종이/마커 글자가 가짜 밴드로 오검출되는 것을 막기 위함.
def _validated_composite_corners(corners):
    import cv2
    points = np.asarray(corners, dtype=np.float32)
    if (points.shape != (4, 2) or not np.isfinite(points).all()
            or not cv2.isContourConvex(points)
            or abs(cv2.contourArea(points)) < 1):
        raise ValueError("Select four distinct corners forming a convex quadrilateral in perimeter order.")
    return points


def warp_uv_to_visible(uv_img, uv_corners, vis_size, background=0):
    """UV 이미지를 4개 코너 기준으로 가시광 이미지 크기(vis_size)에 맞게 편다.
    uv_corners: [(x,y) x4] 순서는 좌상→우상→우하→좌하 (기존 펴기 탭과 동일 규약).
    반환: vis_size 크기로 변환된 PIL RGB 이미지."""
    import cv2
    w, h = vis_size
    src = _validated_composite_corners(uv_corners)
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    M = cv2.getPerspectiveTransform(src, dst)
    arr = np.array(uv_img.convert("RGB"))
    out = cv2.warpPerspective(arr, M, (w, h), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(background,) * 3)
    return Image.fromarray(out, "RGB")


def warp_visible_to_uv(vis_img, uv_corners, uv_size):
    """warp_uv_to_visible의 역방향 — 가시광 이미지를 같은 매핑으로 거꾸로
    적용해 UV 캔버스 크기(uv_size)에 맞춘다. UV 배경에 가시광을 참고용으로
    겹쳐 보여주는 라이브 미리보기에 쓴다."""
    import cv2
    w, h = uv_size
    vw, vh = vis_img.size
    dst = _validated_composite_corners(uv_corners)
    src = np.array([[0, 0], [vw - 1, 0], [vw - 1, vh - 1], [0, vh - 1]], dtype=np.float32)
    M = cv2.getPerspectiveTransform(src, dst)
    arr = np.array(vis_img.convert("RGB"))
    out = cv2.warpPerspective(arr, M, (w, h), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    return Image.fromarray(out, "RGB")


def blend_visible_uv(vis_img, uv_warped, uv_opacity=0.6, bright_bands=True):
    """화면/저장용 블렌드. UV가 어두운(=신호 없는) 영역일수록 가시광이 더
    비쳐 보이도록, UV 밝기를 알파값으로도 같이 써서 자연스러운 합성을 만든다.
    uv_opacity: UV 레이어 전체의 최대 불투명도(0~1) — 슬라이더로 조절."""
    vis = np.array(vis_img.convert("RGB"), dtype=np.float32)
    uv = np.array(uv_warped.convert("RGB"), dtype=np.float32)
    uv_gray = uv.mean(axis=2, keepdims=True) / 255.0   # UV 밝기를 0~1 알파로
    if not bright_bands:
        uv_gray = 1.0 - uv_gray
    alpha = np.clip(uv_gray * uv_opacity, 0, 1)
    out = vis * (1 - alpha) + uv * alpha
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def blend_for_uv_canvas(uv_img, vis_warped_to_uv, vis_opacity=0.6):
    """코너 지정 캔버스(좌표계=UV)용 라이브 블렌드. UV는 또렷하게, 가시광은
    vis_opacity만큼만 얹는다(여긴 UV가 메인이라 단순 선형 블렌드면 충분 —
    blend_visible_uv처럼 UV 밝기를 알파로 쓰지 않음)."""
    uv = np.array(uv_img.convert("RGB"), dtype=np.float32)
    vis = np.array(vis_warped_to_uv.convert("RGB"), dtype=np.float32)
    out = uv * (1 - vis_opacity) + vis * vis_opacity
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def uv_only_grayscale(uv_warped, bright_bands=True):
    """분석(밴드 검출)에 쓸 그레이스케일 — UV 강도만, 가시광 정보는 전혀 섞지
    않는다. analyze()가 기대하는 형태(np.uint8 2D 배열)와 동일하게 만든다."""
    gray = np.array(uv_warped.convert("L"), dtype=np.uint8)
    # Lane.analyze expects dark bands on a light background.
    return 255 - gray if bright_bands else gray


# ═══════════════════════════════════════════════════════════════════
#  편집 연산 재생(replay) 엔진 — 되돌리기/다시하기
# ═══════════════════════════════════════════════════════════════════
# 이미지 스냅샷을 단계마다 쌓지 않고, '연산 기록만 가볍게 들고 있다가
# 필요할 때 처음부터 다시 계산'한다.
#   - pristine_orig: 마지막 '새 원본' 시점 이미지(로드 시/합성 임포트 시)
#   - edit_ops: pristine 이후 순서대로 적용된 (연산이름, 파라미터) 목록
# 화면용 _orig = pristine + edit_ops를 처음부터 재적용한 결과. 되돌리기/
# 다시하기는 리스트를 지우지 않고 '몇 개까지 재생할지' 포인터만 옮긴다.
#
# 합성 임포트 세션에서는 재생 시작 그레이스케일 오버라이드(UV 단독 강도)가
# _edit_gray_pristine에 고정돼 있어, 회전/자르기/펴기 같은 기하 연산이
# 이미지와 함께 이 오버라이드도 변환하며 분석용 좌표계 정렬을 유지한다.
def apply_bow_correction(img, amount):
    """img(PIL Image)에 곡률 보정을 적용한다. 각 열(x)을 중심에서 멀수록
    0에 가깝고 중앙에서 amount(px)만큼 큰 포물선 모양으로 수직 이동시킨다
    (cv2.remap, BORDER_REFLECT). amount>0: 처진 모양을 위로 당겨 편다,
    amount<0: 솟은 모양을 아래로 당겨 편다.

    가장자리는 BORDER_REPLICATE(가장자리 픽셀을 그대로 늘여씀)이 아니라
    BORDER_REFLECT(거울처럼 반사)를 쓴다 — 실제 원본 픽셀은 아니지만(그건
    이 시점까지의 회전·자르기 전체를 누적 계산해 pristine에서 역매핑해야
    해서 훨씬 큰 작업), 밋밋하게 늘어나 보이는 것보다 자연스럽다(실사용
    피드백으로 교체).

    모듈 레벨 함수인 이유: apply_edit_op()가 Analyzer 클래스 정의보다
    앞에서 이 함수를 참조해야 한다(클래스 내부 staticmethod로 두면
    순환 의존이 생김)."""
    if amount == 0:
        return img
    return _strip_remap(img, amount, bow=True)


def apply_shear_correction(img, amount, vertical=0, trapezoid=0):
    """img(PIL Image)에 기울기(전단) 보정을 적용한다. bow_correct가 열(x)
    기준 '세로' 포물선 이동인 것과 달리, 이건 행(y) 기준 '가로' 선형 이동
    이다 — 사진이 평행사변형으로 기울어져 찍혔을 때(젤 본체는 직사각형인데
    카메라/스캐너가 비스듬해 위아래 변의 x가 서로 어긋난 경우) 각 행을
    세로 위치에 비례해 좌우로 밀어 직사각형으로 되돌린다.

    amount(px): 이미지 위쪽(y=0)과 아래쪽(y=h-1) 사이의 총 가로 이동량.
    vertical(px): 왼쪽과 오른쪽 사이의 총 세로 이동량. 양수는 왼쪽이
    아래로 처진 사진을 편다. 두 전단을 합성해 한 번만 보간하며 크기는 유지한다.
    trapezoid(%): 중앙 정렬된 사다리꼴의 폭 차이(-80..80).
    양수는 좁은 윗변, 음수는 좁은 아랫변을 원근 변환으로 펼친다.
    중심 행(h/2)은 이동 없음, 위쪽 절반은 -amount/2 ~ 0, 아래쪽 절반은
    0 ~ +amount/2로 선형 이동한다(부호는 위쪽 기준 오른쪽으로 치우친
    사진을 왼쪽으로 당겨 펴는 방향). cv2.remap, BORDER_REFLECT로 빈
    가장자리를 거울처럼 반사해 채운다(apply_bow_correction과 동일한
    이유로 BORDER_REPLICATE에서 교체).

    bow_correct처럼 모듈 레벨 함수 — apply_edit_op()가 참조해야 하므로
    클래스 안에 두면 순환 의존이 생긴다."""
    if not np.isfinite(trapezoid) or abs(trapezoid) > 80:
        raise ValueError('Trapezoid correction must be between -80 and 80 percent')
    if amount == 0 and vertical == 0 and trapezoid == 0:
        return img
    return _strip_remap(img, amount, bow=False, vertical=vertical, trapezoid=trapezoid)


def _strip_remap(img, amount, bow, rows=128, offsets=None, vertical=0, trapezoid=0):
    """Bound coordinate buffers to a strip; retain full-source border semantics."""
    import cv2
    arr = np.asarray(img if img.mode == "RGB" else img.convert("RGB"))
    h, w = arr.shape[:2]
    out = np.empty_like(arr)
    xs = np.arange(w, dtype=np.float32)
    if bow:
        shift = (float(amount) * ((xs - w / 2.0) / (w / 2.0)) ** 2
                 if offsets is None else np.asarray(offsets, dtype=np.float32))
    for start in range(0, h, rows):
        end = min(start + rows, h)
        ys = np.arange(start, end, dtype=np.float32)
        map_x, map_y = np.meshgrid(xs, ys)
        if trapezoid:
            # Inverse homography from the output rectangle to a centered
            # source trapezoid. Also correct vertical perspective, not just x.
            a = 1.0 - max(float(trapezoid), 0) / 100.0
            b = 1.0 + min(float(trapezoid), 0) / 100.0
            y = map_y / max(h - 1, 1)
            y = a * y / (b + (a - b) * y)
            map_x = (w - 1) / 2.0 + (map_x - (w - 1) / 2.0) * (a + (b - a) * y)
            map_y = y * max(h - 1, 1)
        if bow:
            map_y -= shift[np.newaxis, :]
        elif vertical or trapezoid:
            # Compose the inverse of two shears in one sampling pass. Unlike
            # subtracting both independent offsets simultaneously, this remains
            # invertible even for large corrections on small images.
            map_y -= float(vertical) * ((map_x - w / 2.0) / max(w - 1, 1))
            map_x -= float(amount) * ((map_y - h / 2.0) / max(h - 1, 1))
        else:
            shift = float(amount) * ((ys - h / 2.0) / max(h - 1, 1))
            map_x -= shift[:, np.newaxis]
        cv2.remap(arr, map_x, map_y, interpolation=cv2.INTER_LINEAR,
                  dst=out[start:end], borderMode=cv2.BORDER_REFLECT)
    return Image.fromarray(out, "RGB")


def reference_curve(points, xs):
    """Shape-preserving interpolation shared by guide drawing and remapping."""
    from scipy.interpolate import PchipInterpolator
    points = np.asarray(points, dtype=float)
    if (points.ndim != 2 or points.shape[1] != 2 or len(points) < 2
            or not np.isfinite(points).all() or np.any(np.diff(points[:, 0]) <= 0)):
        raise ValueError("Reference points must be finite and ordered left to right")
    return PchipInterpolator(points[:, 0], points[:, 1])(
        np.clip(xs, points[0, 0], points[-1, 0]))


def apply_reference_curve(img, points, baseline=None):
    ys = reference_curve(points, np.arange(img.width, dtype=np.float32))
    target = float(np.mean(np.asarray(points)[:, 1]))
    offsets = target - ys if baseline is None else ys - baseline
    if np.max(np.abs(offsets)) < 1e-6:
        return img
    return _strip_remap(img, 0, bow=True, offsets=offsets)


def apply_edit_op(img, gray_override, op_name, params):
    """단일 편집 연산을 img(PIL RGB)에 적용해 (새 이미지, 새 gray_override)를
    반환한다. gray_override는 WB 합성 적용 중일 때만 None이 아니며, 보통의
    기하 연산(회전/자르기 등)은 입력으로 받은 gray_override를 그대로 통과
    시킨다 — WB 합성 이후 추가된 회전/자르기는 화면(_orig)뿐 아니라 분석용
    그레이스케일에도 동일하게 적용되어야 같은 좌표계를 유지하기 때문이다."""
    if op_name == "rotate":
        deg = params["deg"]
        out = img.rotate(-deg, expand=True)
        return out, _reapply_gray_geom(gray_override, lambda a: _np_rotate90(a, deg))
    if op_name == "flip":
        d = params["dir"]
        out = ImageOps.mirror(img) if d == "h" else ImageOps.flip(img)
        return out, _reapply_gray_geom(gray_override, lambda a: (np.fliplr(a) if d == "h" else np.flipud(a)))
    if op_name == 'crop':
        left, top, right, bottom = params['box']
        return img.crop((left, top, right, bottom)), (
            None if gray_override is None else gray_override[top:bottom, left:right].copy())
    if op_name == "invert_colors":
        out = ImageOps.invert(img.convert("RGB"))
        return out, gray_override  # 색상 반전은 화면용 RGB만 바꿈(그레이스케일 오버라이드는 UV 신호이므로 무관)
    if op_name == "fine_rotate":
        deg = params["deg"]
        out = img.rotate(-deg, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
        gray = _reapply_gray_geom(gray_override, lambda a: np.array(
            Image.fromarray(a).rotate(-deg, resample=Image.BICUBIC, expand=False, fillcolor=255)))
        return out, gray
    if op_name == "bow_correct":
        out = apply_bow_correction(img, params["amount"])
        gray = _reapply_gray_geom(gray_override, lambda a: np.array(
            apply_bow_correction(Image.fromarray(a), params["amount"]).convert("L")))
        return out, gray
    if op_name == "reference_bow":
        out = apply_reference_curve(img, params["points"], params.get("baseline"))
        gray = _reapply_gray_geom(gray_override, lambda a: np.array(
            apply_reference_curve(Image.fromarray(a), params["points"], params.get("baseline")).convert("L")))
        return out, gray
    if op_name == "shear_correct":
        out = apply_shear_correction(img, params["amount"], params.get("vertical", 0), params.get('trapezoid', 0))
        gray = _reapply_gray_geom(gray_override, lambda a: np.array(
            apply_shear_correction(Image.fromarray(a), params["amount"], params.get("vertical", 0), params.get('trapezoid', 0)).convert("L")))
        return out, gray
    if op_name in ("adjust", "document"):
        # 밝기/대비/톤커브는 화면 표시용 파라미터일 뿐 픽셀 자체를 바꾸지
        # 않으므로 그대로 통과시킨다. 이 op가 되돌리기 기록에 남는 이유는
        # _replay_history()가 재생 중 만난 가장 최근 상태 params를 읽어
        # 관련 위젯에 되돌려 놓기 위함뿐이다.
        return img, gray_override
    if op_name == "lanes":
        # 레인 구성(개수/경계/이름/종류/마커)도 'adjust'와 같은 이유로
        # 패스스루 — 픽셀은 안 바꾸고, _replay_history()가 가장 최근
        # 'lanes'의 params를 읽어 레인 목록을 복원하는 데만 쓰인다.
        return img, gray_override
    if op_name == "warp":
        import cv2
        src = np.array(params["corners"], dtype=np.float32)
        tl, tr_, br, bl = src
        wt = np.linalg.norm(tr_ - tl); wb = np.linalg.norm(br - bl)
        hl = np.linalg.norm(bl - tl); hr = np.linalg.norm(br - tr_)
        ow = max(int(round(max(wt, wb))), 10); oh = max(int(round(max(hl, hr))), 10)
        dst = np.array([[0, 0], [ow - 1, 0], [ow - 1, oh - 1], [0, oh - 1]], dtype=np.float32)
        M = cv2.getPerspectiveTransform(src, dst)
        out_arr = cv2.warpPerspective(np.array(img.convert("RGB")), M, (ow, oh),
                                      flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                      borderValue=(255, 255, 255))
        new_gray = None
        if gray_override is not None:
            gray_rgb = np.stack([gray_override] * 3, axis=-1).astype(np.uint8)
            warped_gray = cv2.warpPerspective(gray_rgb, M, (ow, oh), flags=cv2.INTER_LINEAR,
                                              borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
            new_gray = warped_gray[:, :, 0]
        return Image.fromarray(out_arr, "RGB"), new_gray
    raise ValueError(f"알 수 없는 편집 연산: {op_name}")


def _np_rotate90(arr, deg):
    """90/180/-90도 회전을 그레이스케일 numpy 배열(분석용 오버라이드)에
    적용한다. PIL의 Image.rotate(expand=True)와 동일한 의미가 되도록
    np.rot90을 쓴다(반시계 기준이라 부호를 PIL과 맞춰 보정)."""
    k = {90: -1, -90: 1, 180: 2, -180: 2}.get(deg, 0)
    if k == 0:
        return arr
    return np.rot90(arr, k=k)


def _reapply_gray_geom(gray_override, fn):
    """gray_override가 있을 때만 기하 변환 함수를 적용하고, 없으면 그대로
    None을 통과시키는 공용 헬퍼 — 매 분기마다 'if gray_override is not None'을
    반복 쓰지 않기 위함."""
    if gray_override is None:
        return None
    return fn(gray_override)
