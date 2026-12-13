#!/usr/bin/env python3
"""Regenerates the images in docs/images from the real application code.

Run from the repository root, under an X server (for example: xvfb-run -a python tools/make_docs_images.py).
The webcam picture is an illustrated placeholder, so no real person appears in the images.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
OUT = os.path.join(ROOT, "docs", "images")
os.makedirs(OUT, exist_ok=True)

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QRadialGradient
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QApplication, QTabWidget

app = QApplication([])
from screenbubble.app import STYLE, MainWindow
from screenbubble.shapes import BORDER_STYLES, MARGIN, SHAPES, BubbleConfig, paint_bubble, shape_aspect

app.setStyleSheet(STYLE)


def avatar(w=640, h=480, hue=0) -> QImage:
    """Illustrated stand-in for a webcam frame."""
    img = QImage(w, h, QImage.Format_RGB888)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#ffb36b") if hue == 0 else QColor("#7cd1b8"))
    g.setColorAt(1, QColor("#3a86ff") if hue == 0 else QColor("#5b5fef"))
    p.fillRect(img.rect(), g)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 38))
    p.drawEllipse(QPointF(w * 0.15, h * 0.2), h * 0.28, h * 0.28)
    p.setBrush(QColor("#27304a"))
    p.drawEllipse(QRectF(w * 0.2, h * 0.68, w * 0.6, h * 0.8))          # shoulders
    p.setBrush(QColor("#f1c9a5"))
    p.drawRoundedRect(QRectF(w * 0.455, h * 0.52, w * 0.09, h * 0.2), 10, 10)   # neck
    p.drawEllipse(QRectF(w * 0.36, h * 0.16, w * 0.28, h * 0.46))       # head
    p.setBrush(QColor("#2b2118"))
    p.drawChord(QRectF(w * 0.35, h * 0.13, w * 0.30, h * 0.34), 0, 180 * 16)  # hair
    p.setBrush(QColor("#2b2118"))
    p.drawEllipse(QRectF(w * 0.43, h * 0.36, w * 0.025, h * 0.04))
    p.drawEllipse(QRectF(w * 0.545, h * 0.36, w * 0.025, h * 0.04))
    p.end()
    return img


def sheet(items, cols, cell, label_h, bg="#15171d") -> QImage:
    rows = (len(items) + cols - 1) // cols
    img = QImage(cols * cell, rows * (cell + label_h), QImage.Format_ARGB32)
    img.fill(QColor(bg))
    p = QPainter(img)
    f = QFont(p.font()); f.setPixelSize(15); p.setFont(f)
    fr = avatar()
    for i, (label, cfg) in enumerate(items):
        col, row = i % cols, i // cols
        size = cell - 2 * MARGIN
        cfg.size = size
        h = int(size / shape_aspect(cfg.shape))
        p.save()
        p.translate(col * cell + MARGIN, row * (cell + label_h) + MARGIN + (size - h) / 2)
        paint_bubble(p, QRectF(0, 0, size, h), cfg, fr, 0.55)
        p.restore()
        p.setPen(QColor("#c8ccd8"))
        p.drawText(QRectF(col * cell, row * (cell + label_h) + cell - 6, cell, label_h + 6), Qt.AlignHCenter | Qt.AlignTop, label)
    p.end()
    return img


# ---- shapes and borders
palette = [("#ff4d6d", "#7c4dff"), ("#2ec4b6", "#3a86ff"), ("#ffbe0b", "#fb5607")]
styles = ["Solid", "Gradient", "Neon", "Double", "Glow", "Dashed", "Rainbow", "Solid", "Gradient", "Neon", "Double"]
items = []
for i, name in enumerate(SHAPES):
    c1, c2 = palette[i % 3]
    items.append((name, BubbleConfig(shape=name, border_style=styles[i], border_width=8, color1=c1, color2=c2)))
sheet(items, 6, 210, 26).save(os.path.join(OUT, "shapes.png"))
items = [(s, BubbleConfig(shape="Circle", border_style=s, border_width=9, color1="#ff4d6d", color2="#7c4dff")) for s in BORDER_STYLES]
sheet(items, 4, 210, 26).save(os.path.join(OUT, "borders.png"))

# ---- banner
W, H = 1280, 360
ban = QImage(W, H, QImage.Format_ARGB32)
p = QPainter(ban)
p.setRenderHint(QPainter.Antialiasing)
g = QLinearGradient(0, 0, W, H)
g.setColorAt(0, QColor("#1b1e2b")); g.setColorAt(1, QColor("#0f1017"))
p.fillRect(ban.rect(), g)
rg = QRadialGradient(W * 0.82, H * 0.45, 380)
rg.setColorAt(0, QColor(124, 77, 255, 70)); rg.setColorAt(1, QColor(124, 77, 255, 0))
p.fillRect(ban.rect(), rg)
QSvgRenderer(os.path.join(ROOT, "screenbubble", "icon.svg")).render(p, QRectF(70, 82, 196, 196))
p.setPen(QColor("#ffffff"))
f = QFont("DejaVu Sans"); f.setPixelSize(64); f.setBold(True); p.setFont(f)
p.drawText(QRectF(300, 84, 600, 90), Qt.AlignLeft | Qt.AlignVCenter, "ScreenBubble")
p.setPen(QColor("#aab0c2"))
f.setBold(False); f.setPixelSize(24); p.setFont(f)
p.drawText(QRectF(302, 176, 520, 130), Qt.AlignLeft | Qt.TextWordWrap,
           "Screen recorder for Linux with a\nwebcam bubble you can drag\naround while you record.")
fr = avatar()
for i, (name, st, c1, c2, size) in enumerate([("Hexagon", "Neon", "#2ec4b6", "#3a86ff", 150), ("Circle", "Gradient", "#ff4d6d", "#7c4dff", 190), ("Heart", "Solid", "#ffbe0b", "#fb5607", 130)]):
    cfg = BubbleConfig(shape=name, size=size, border_style=st, border_width=8, color1=c1, color2=c2)
    p.save(); p.translate(900 + i * 125 - (10 if i == 2 else 0), 70 + [60, 20, 150][i]); paint_bubble(p, QRectF(0, 0, size, size), cfg, fr, 0.5); p.restore()
p.end()
ban.save(os.path.join(OUT, "banner.png"))

# ---- application window
w = MainWindow()
w.setFixedSize(560, 780)
w.bubble.hide()
# illustrative device names (this machine has no camera or sound server)
w.combo_cam.clear(); w.combo_cam.addItem("Integrated Camera (/dev/video0)", "/dev/video0")
w.out_dir = "/home/you/Videos/ScreenBubble"; w.ed_dir.setText(w.out_dir)
w.combo_window.clear()
for t in ("Terminal  [1100x700]", "Firefox - Documentation  [1600x900]", "Code - screenbubble  [1500x950]"):
    w.combo_window.addItem(t, 1)
w.show()
tabs = w.findChild(QTabWidget)
app.processEvents()
for idx, name in enumerate(("app-capture", "app-webcam", "app-audio")):
    tabs.setCurrentIndex(idx)
    app.processEvents()
    w.grab().save(os.path.join(OUT, name + ".png"))
w.mode_btns["window"].click(); tabs.setCurrentIndex(0)
w.combo_window.clear()
for t_ in ("Terminal  [1100x700]", "Firefox - Documentation  [1600x900]", "Code - screenbubble  [1500x950]"):
    w.combo_window.addItem(t_, 1)
app.processEvents()
w.grab().save(os.path.join(OUT, "app-capture-window.png"))
print("images written to", OUT)
os._exit(0)
