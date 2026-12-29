"""bandwagon.theme

디자인 토큰(색상)과 채널/레인 팔레트.

(BandWagon v1.1을 모듈로 분할한 것 — 동작은 원본과 동일.)
"""
from PyQt5.QtGui import QColor

__all__ = [
    "INK0", "INK1", "INK2", "INK3", "INK4", "CYAN", "ROSE", "LIME",
    "INKT", "MUTE", "LINE", "LINE2", "GRIDC", "CH_COLOR", "LANE_PALETTE",
]

# ── Fluent 스타일: 중립 다크 표면 + 밝은 파란색 강조 ───────────────
INK0 = "#191919"
INK1 = "#202020"
INK2 = "#272727"
INK3 = "#323232"
INK4 = "#3d3d3d"
CYAN = "#60cdff"
ROSE = "#f4737f"
LIME = "#5ad19a"
INKT = "#f3f3f3"
MUTE = "#b0b0b0"
LINE = "#383838"
LINE2 = "#606060"
GRIDC = "#303030"

CH_COLOR = {
    "RGB":   QColor(238, 242, 247),
    "Red":   QColor(244, 115, 127),
    "Green": QColor(90, 209, 154),
    "Blue":  QColor(63, 180, 230),
}

LANE_PALETTE = [
    QColor(255, 196, 61),   # Amber Gold (Lane 0 / Marker)
    QColor(255, 107, 122),  # Coral Rose
    QColor(74, 222, 128),   # Mint Green
    QColor(255, 146, 72),   # Tangerine Orange
    QColor(232, 121, 249),  # Orchid Magenta
    QColor(190, 242, 100),  # Lime Yellow
    QColor(255, 118, 178),  # Hot Pink
    QColor(192, 132, 252),  # Soft Violet
]
