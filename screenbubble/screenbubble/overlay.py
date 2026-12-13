"""The floating webcam bubble.

It is an ordinary always-on-top window, so it ends up in the screen recording
naturally, and the user can drag it anywhere - also while recording.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from PyQt5.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QPainter, QPainterPath, QPainterPathStroker, QRegion
from PyQt5.QtWidgets import QAction, QActionGroup, QMenu, QWidget

from . import x11util
from .shapes import (BORDER_STYLES, MARGIN, SHAPES, BubbleConfig, paint_bubble,
                     shape_aspect, shape_path)

MIN_SIZE, MAX_SIZE = 90, 900

CORNERS = {
    "Top left": (0, 0),
    "Top right": (1, 0),
    "Bottom left": (0, 1),
    "Bottom right": (1, 1),
}


class BubbleWindow(QWidget):
    configChanged = pyqtSignal()      # emitted when the user changes something from the bubble itself
    hideRequested = pyqtSignal()

    def __init__(self, cfg: BubbleConfig):
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                 | Qt.NoDropShadowWindowHint)
        super().__init__(None, flags)
        self.cfg = cfg
        self._frame: Optional[QImage] = None
        self._status = "Starting camera..."
        self._drag: Optional[QPoint] = None
        self._t0 = time.monotonic()
        self._menu_hook: Optional[Callable[[QMenu], None]] = None

        self._composited = x11util.compositor_running()
        if self._composited:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.OpenHandCursor)
        self.setWindowTitle("ScreenBubble webcam")
        self.setToolTip("Drag to move  |  Scroll to resize  |  Right-click for options")

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)
        self._apply_geometry(keep_center=False)

    # ------------------------------------------------------------ public API
    def set_menu_hook(self, fn: Callable[[QMenu], None]):
        """Let the main window add its own entries (start/stop/pause) to the context menu."""
        self._menu_hook = fn

    def set_frame(self, img: QImage):
        self._frame = img

    def set_status(self, text: str):
        self._status = text

    def apply_config(self, cfg: BubbleConfig):
        self.cfg = cfg
        self._apply_geometry(keep_center=True)
        self.update()

    def bubble_rect(self) -> QRect:
        """Bubble bounds in screen coordinates (without the margin used for glow/shadow)."""
        w, h = self._bubble_size()
        g = self.geometry()
        return QRect(g.left() + MARGIN, g.top() + MARGIN, w, h)

    def snap_to(self, corner: str, area: QRect, margin: int = 24):
        cx, cy = CORNERS.get(corner, (1, 1))
        w, h = self._bubble_size()
        x = area.left() + margin if cx == 0 else area.right() - margin - w + 1
        y = area.top() + margin if cy == 0 else area.bottom() - margin - h + 1
        self.move(int(x - MARGIN), int(y - MARGIN))

    def showEvent(self, e):
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    # ---------------------------------------------------------------- layout
    def _bubble_size(self) -> tuple[int, int]:
        w = max(MIN_SIZE, min(MAX_SIZE, int(self.cfg.size)))
        h = int(round(w / shape_aspect(self.cfg.shape)))
        return w, h

    def _apply_geometry(self, keep_center: bool):
        center = self.geometry().center() if keep_center else None
        w, h = self._bubble_size()
        self.setFixedSize(w + 2 * MARGIN, h + 2 * MARGIN)
        if center is not None:
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
        self._update_mask()

    def _update_mask(self):
        """Without a compositor there is no real transparency: cut the window to the shape instead."""
        if self._composited:
            return
        w, h = self._bubble_size()
        path = shape_path(self.cfg.shape, QRectF(MARGIN, MARGIN, w, h))
        stroker = QPainterPathStroker()
        stroker.setWidth(max(1, self.cfg.border_width) + 2)
        outline = stroker.createStroke(path).united(path)
        self.setMask(QRegion(outline.toFillPolygon().toPolygon()))

    # -------------------------------------------------------------- painting
    def paintEvent(self, _):
        p = QPainter(self)
        if not self._composited:
            p.fillRect(self.rect(), Qt.black)
        w, h = self._bubble_size()
        paint_bubble(p, QRectF(MARGIN, MARGIN, w, h), self.cfg, self._frame,
                     time.monotonic() - self._t0, self._status)
        p.end()

    # ----------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPos() - self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPos() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            names = list(SHAPES)
            self.cfg.shape = names[(names.index(self.cfg.shape) + 1) % len(names)]
            self._apply_geometry(keep_center=True)
            self.configChanged.emit()

    def wheelEvent(self, e):
        step = 14 if e.angleDelta().y() > 0 else -14
        self.cfg.size = max(MIN_SIZE, min(MAX_SIZE, self.cfg.size + step))
        self._apply_geometry(keep_center=True)
        self.configChanged.emit()

    # ----------------------------------------------------------- context menu
    def contextMenuEvent(self, e):
        menu = QMenu(self)
        if self._menu_hook:
            self._menu_hook(menu)
            menu.addSeparator()

        sm = menu.addMenu("Shape")
        grp = QActionGroup(sm)
        for name in SHAPES:
            a = sm.addAction(name)
            a.setCheckable(True)
            a.setChecked(name == self.cfg.shape)
            grp.addAction(a)
            a.triggered.connect(lambda _=False, n=name: self._set("shape", n))

        bm = menu.addMenu("Border")
        grp2 = QActionGroup(bm)
        for name in BORDER_STYLES:
            a = bm.addAction(name)
            a.setCheckable(True)
            a.setChecked(name == self.cfg.border_style)
            grp2.addAction(a)
            a.triggered.connect(lambda _=False, n=name: self._set("border_style", n))

        zm = menu.addMenu("Size")
        for label, val in (("Small", 180), ("Medium", 280), ("Large", 420), ("Huge", 620)):
            zm.addAction(label).triggered.connect(lambda _=False, v=val: self._set("size", v))

        cm = menu.addMenu("Move to corner of screen")
        scr = self.screen().geometry() if self.screen() else QRect(0, 0, 1920, 1080)
        for name in CORNERS:
            cm.addAction(name).triggered.connect(lambda _=False, n=name, s=scr: self.snap_to(n, s))

        mir = menu.addAction("Mirror image")
        mir.setCheckable(True)
        mir.setChecked(self.cfg.mirror)
        mir.triggered.connect(lambda v: self._set("mirror", bool(v)))
        sh = menu.addAction("Drop shadow")
        sh.setCheckable(True)
        sh.setChecked(self.cfg.shadow)
        sh.triggered.connect(lambda v: self._set("shadow", bool(v)))

        menu.addSeparator()
        menu.addAction("Hide webcam").triggered.connect(self.hideRequested.emit)
        menu.exec_(e.globalPos())

    def _set(self, field: str, value):
        setattr(self.cfg, field, value)
        self._apply_geometry(keep_center=True)
        self.update()
        self.configChanged.emit()
