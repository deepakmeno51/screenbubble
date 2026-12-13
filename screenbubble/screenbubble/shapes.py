"""Bubble shapes and border styles.

Everything here is pure QPainter drawing so the same code renders the live
webcam bubble, the gallery icons in the settings window and the test sheet.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QConicalGradient, QFont, QImage, QLinearGradient, QPainter,
    QPainterPath, QPen, QBrush,
)

# ---------------------------------------------------------------- shape paths

def _fit_square(r: QRectF) -> QRectF:
    s = min(r.width(), r.height())
    return QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s)


def _rounded_polygon(points: list[QPointF], radius: float) -> QPainterPath:
    """Polygon whose corners are softened with quadratic curves."""
    n = len(points)
    path = QPainterPath()
    for i in range(n):
        p_prev, p, p_next = points[i - 1], points[i], points[(i + 1) % n]

        def toward(a: QPointF, b: QPointF, dist: float) -> QPointF:
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = math.hypot(dx, dy) or 1.0
            d = min(dist, length / 2)
            return QPointF(a.x() + dx / length * d, a.y() + dy / length * d)

        start = toward(p, p_prev, radius)
        end = toward(p, p_next, radius)
        if i == 0:
            path.moveTo(start)
        else:
            path.lineTo(start)
        path.quadTo(p, end)
    path.closeSubpath()
    return path


def _regular_polygon(r: QRectF, sides: int, rotation: float, corner: float) -> QPainterPath:
    sq = _fit_square(r)
    cx, cy, rad = sq.center().x(), sq.center().y(), sq.width() / 2
    pts = [
        QPointF(cx + rad * math.cos(rotation + 2 * math.pi * i / sides),
                cy + rad * math.sin(rotation + 2 * math.pi * i / sides))
        for i in range(sides)
    ]
    return _rounded_polygon(pts, rad * corner)


def circle(r: QRectF) -> QPainterPath:
    p = QPainterPath()
    p.addEllipse(_fit_square(r))
    return p


def rounded(r: QRectF) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(r, min(r.width(), r.height()) * 0.2, min(r.width(), r.height()) * 0.2)
    return p


def rectangle(r: QRectF) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(r, 4, 4)
    return p


def squircle(r: QRectF) -> QPainterPath:
    sq = _fit_square(r)
    cx, cy, a = sq.center().x(), sq.center().y(), sq.width() / 2
    n, steps = 4.6, 180
    p = QPainterPath()
    for i in range(steps):
        t = 2 * math.pi * i / steps
        c, s = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(c) ** (2 / n), c)
        y = a * math.copysign(abs(s) ** (2 / n), s)
        pt = QPointF(cx + x, cy + y)
        p.moveTo(pt) if i == 0 else p.lineTo(pt)
    p.closeSubpath()
    return p


def hexagon(r: QRectF) -> QPainterPath:
    return _regular_polygon(r, 6, math.pi / 2, 0.22)


def octagon(r: QRectF) -> QPainterPath:
    return _regular_polygon(r, 8, math.pi / 8, 0.16)


def diamond(r: QRectF) -> QPainterPath:
    return _regular_polygon(r, 4, -math.pi / 2, 0.2)


def triangle(r: QRectF) -> QPainterPath:
    sq = _fit_square(r)
    cx, cy, rad = sq.center().x(), sq.center().y() + sq.height() * 0.06, sq.width() / 2
    pts = [QPointF(cx + rad * math.cos(-math.pi / 2 + 2 * math.pi * i / 3),
                   cy + rad * math.sin(-math.pi / 2 + 2 * math.pi * i / 3)) for i in range(3)]
    return _rounded_polygon(pts, rad * 0.35)


def star(r: QRectF) -> QPainterPath:
    sq = _fit_square(r)
    cx, cy, rad = sq.center().x(), sq.center().y() + sq.height() * 0.03, sq.width() / 2
    pts = []
    for i in range(10):
        radius = rad if i % 2 == 0 else rad * 0.5
        ang = -math.pi / 2 + math.pi * i / 5
        pts.append(QPointF(cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    return _rounded_polygon(pts, rad * 0.12)


def heart(r: QRectF) -> QPainterPath:
    sq = _fit_square(r)
    steps = 200
    raw = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        raw.append((x, y))
    xs, ys = [p[0] for p in raw], [p[1] for p in raw]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    scale = sq.width() / max(maxx - minx, maxy - miny)
    ox = sq.center().x() - (minx + maxx) / 2 * scale
    oy = sq.center().y() - (miny + maxy) / 2 * scale
    p = QPainterPath()
    for i, (x, y) in enumerate(raw):
        pt = QPointF(ox + x * scale, oy + y * scale)
        p.moveTo(pt) if i == 0 else p.lineTo(pt)
    p.closeSubpath()
    return p


def blob(r: QRectF) -> QPainterPath:
    sq = _fit_square(r)
    cx, cy, a = sq.center().x(), sq.center().y(), sq.width() / 2
    steps = 240
    p = QPainterPath()
    for i in range(steps):
        t = 2 * math.pi * i / steps
        k = 1 + 0.07 * math.sin(3 * t + 0.6) + 0.045 * math.sin(5 * t + 1.9) + 0.025 * math.sin(2 * t)
        k /= 1.14
        pt = QPointF(cx + a * k * math.cos(t), cy + a * k * math.sin(t))
        p.moveTo(pt) if i == 0 else p.lineTo(pt)
    p.closeSubpath()
    return p


# name -> (path builder, width/height aspect of the bubble window)
SHAPES = {
    "Circle": (circle, 1.0),
    "Rounded": (rounded, 4 / 3),
    "Rectangle": (rectangle, 16 / 9),
    "Squircle": (squircle, 1.0),
    "Hexagon": (hexagon, 1.0),
    "Octagon": (octagon, 1.0),
    "Diamond": (diamond, 1.0),
    "Triangle": (triangle, 1.0),
    "Star": (star, 1.0),
    "Heart": (heart, 1.0),
    "Blob": (blob, 1.0),
}

BORDER_STYLES = ["None", "Solid", "Dashed", "Double", "Gradient", "Rainbow", "Glow", "Neon"]


def shape_aspect(name: str) -> float:
    return SHAPES.get(name, SHAPES["Circle"])[1]


def shape_path(name: str, rect: QRectF) -> QPainterPath:
    return SHAPES.get(name, SHAPES["Circle"])[0](rect)


# ------------------------------------------------------------------- config

@dataclass
class BubbleConfig:
    shape: str = "Circle"
    size: int = 280                 # bubble width in pixels
    border_style: str = "Solid"
    border_width: int = 6
    color1: str = "#ff4d6d"
    color2: str = "#7c4dff"
    shadow: bool = True
    mirror: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "BubbleConfig":
        cfg = cls()
        for k, v in d.items():
            if hasattr(cfg, k):
                setattr(cfg, k, type(getattr(cfg, k))(v))
        if cfg.shape not in SHAPES:
            cfg.shape = "Circle"
        if cfg.border_style not in BORDER_STYLES:
            cfg.border_style = "Solid"
        return cfg


# Space around the bubble inside its window, so glow and shadow are not clipped.
MARGIN = 26


# ------------------------------------------------------------------ drawing

def _cover_rect(img_w: int, img_h: int, target: QRectF) -> QRectF:
    """Source rectangle that fills `target` (center crop, like CSS object-fit: cover)."""
    t_aspect = target.width() / target.height()
    i_aspect = img_w / img_h
    if i_aspect > t_aspect:
        w = img_h * t_aspect
        return QRectF((img_w - w) / 2, 0, w, img_h)
    h = img_w / t_aspect
    return QRectF(0, (img_h - h) / 2, img_w, h)


def paint_bubble(p: QPainter, bounds: QRectF, cfg: BubbleConfig,
                 frame: QImage | None, t: float = 0.0, placeholder: str = "") -> QPainterPath:
    """Draw the complete bubble inside `bounds`; returns the clip path of the picture."""
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    bw = cfg.border_width if cfg.border_style != "None" else 0
    rect = bounds.adjusted(bw / 2, bw / 2, -bw / 2, -bw / 2)
    path = shape_path(cfg.shape, rect)
    c1, c2 = QColor(cfg.color1), QColor(cfg.color2)

    # --- drop shadow (a stack of fading wide strokes, cheap and soft)
    if cfg.shadow:
        p.save()
        p.translate(0, 3)
        for i in range(10, 0, -1):
            col = QColor(0, 0, 0, 9)
            p.setPen(QPen(col, i * 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()

    # --- glow styles draw behind the picture
    if cfg.border_style in ("Glow", "Neon"):
        p.save()
        for i in range(12, 0, -1):
            col = QColor(c1)
            col.setAlpha(14 if cfg.border_style == "Glow" else 10)
            p.setPen(QPen(col, bw + i * 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()

    # --- picture
    p.save()
    p.setClipPath(path)
    br = path.boundingRect()
    if frame is not None and not frame.isNull():
        p.drawImage(br, frame, _cover_rect(frame.width(), frame.height(), br))
    else:
        grad = QLinearGradient(br.topLeft(), br.bottomRight())
        grad.setColorAt(0, QColor("#2b2f3a"))
        grad.setColorAt(1, QColor("#14161c"))
        p.fillRect(br, grad)
        p.setPen(QColor("#8a90a0"))
        f = QFont(p.font())
        f.setPixelSize(max(11, int(br.height() * 0.09)))
        p.setFont(f)
        p.drawText(br, Qt.AlignCenter | Qt.TextWordWrap, placeholder or "No camera")
    p.restore()

    # --- border
    style = cfg.border_style
    if bw <= 0 or style == "None":
        return path
    p.setBrush(Qt.NoBrush)
    if style == "Solid":
        p.setPen(QPen(c1, bw, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif style == "Dashed":
        pen = QPen(c1, bw, Qt.CustomDashLine, Qt.FlatCap, Qt.RoundJoin)
        pen.setDashPattern([2.2, 1.6])
        pen.setDashOffset(-t * 4)
        p.setPen(pen)
        p.drawPath(path)
    elif style == "Double":
        p.setPen(QPen(c1, max(1.5, bw * 0.45), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        inner = shape_path(cfg.shape, rect.adjusted(bw * 0.9, bw * 0.9, -bw * 0.9, -bw * 0.9))
        p.setPen(QPen(c2, max(1.5, bw * 0.45), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(inner)
    elif style == "Gradient":
        grad = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        p.setPen(QPen(QBrush(grad), bw, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif style == "Rainbow":
        grad = QConicalGradient(bounds.center(), -t * 90)
        for i in range(7):
            grad.setColorAt(i / 6, QColor.fromHsv(int(i / 6 * 359) % 360, 200, 255))
        p.setPen(QPen(QBrush(grad), bw, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif style == "Glow":
        p.setPen(QPen(QColor(255, 255, 255, 235), max(2, bw * 0.5), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif style == "Neon":
        p.setPen(QPen(c1, bw * 0.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        core = QColor(255, 255, 255, 230)
        p.setPen(QPen(core, max(1.5, bw * 0.28), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    return path


def render_icon(shape: str, size: int, color: str = "#e8eaf0", fill: bool = True) -> QImage:
    """Small preview of a shape, used for the gallery buttons."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    pad = size * 0.14
    aspect = shape_aspect(shape)
    avail = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    if aspect > 1:
        h = avail.width() / aspect
        avail = QRectF(avail.left(), avail.center().y() - h / 2, avail.width(), h)
    path = shape_path(shape, avail)
    if fill:
        p.fillPath(path, QColor(color))
    else:
        p.setPen(QPen(QColor(color), 2))
        p.drawPath(path)
    p.end()
    return img
