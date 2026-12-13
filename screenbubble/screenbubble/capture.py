"""Capture targets: screens, windows and free regions, plus the on-screen pickers."""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPoint, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPixmap, QRegion
from PyQt5.QtWidgets import QWidget

from . import x11util


def screens() -> list[tuple[str, QRect]]:
    out = []
    for s in QGuiApplication.screens():
        g = s.geometry()
        out.append((f"{s.name()}  ({g.width()}x{g.height()})", QRect(g)))
    return out


def virtual_rect() -> QRect:
    rect = QRect()
    for s in QGuiApplication.screens():
        rect = rect.united(s.geometry())
    return rect


def normalize_rect(r: QRect) -> QRect:
    """Clamp to the desktop and make width/height even (required by yuv420p / libx264)."""
    r = r.intersected(virtual_rect())
    w, h = r.width() - r.width() % 2, r.height() - r.height() % 2
    return QRect(r.x(), r.y(), max(w, 16), max(h, 16))


def grab_desktop() -> QPixmap:
    vr = virtual_rect()
    pm = QPixmap(vr.size())
    pm.fill(Qt.black)
    p = QPainter(pm)
    for s in QGuiApplication.screens():
        g = s.geometry()
        p.drawPixmap(g.topLeft() - vr.topLeft(), s.grabWindow(0))
    p.end()
    return pm


class Selector(QWidget):
    """Full-desktop overlay to drag a region or click a window.

    It paints a screenshot of the desktop (taken before it appeared), so it also works
    without a compositor. Emits picked(rect, window_id); window_id is 0 for regions.
    """
    picked = pyqtSignal(QRect, int)
    cancelled = pyqtSignal()

    def __init__(self, mode: str, background: QPixmap, windows: list[x11util.XWindow]):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.X11BypassWindowManagerHint)
        self.mode = mode
        self.bg = background
        self.windows = windows            # bottom-to-top
        self.vr = virtual_rect()
        self.setGeometry(self.vr)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self._start: Optional[QPoint] = None
        self._cur: Optional[QPoint] = None
        self._hover: Optional[x11util.XWindow] = None

    def begin(self):
        self.show()
        self.setGeometry(self.vr)
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()
        self.grabMouse()

    def _finish(self):
        self.releaseKeyboard()
        self.releaseMouse()
        self.hide()
        self.deleteLater()

    # ------------------------------------------------------------- selection
    def _local_to_global(self, p: QPoint) -> QPoint:
        return p + self.vr.topLeft()

    def _region(self) -> Optional[QRect]:
        if self.mode == "window":
            if self._hover:
                h = self._hover
                return QRect(h.x, h.y, h.w, h.h).translated(-self.vr.topLeft())
            return None
        if self._start is not None and self._cur is not None:
            return QRect(self._start, self._cur).normalized()
        return None

    def _window_at(self, gp: QPoint) -> Optional[x11util.XWindow]:
        for w in reversed(self.windows):
            if QRect(w.x, w.y, w.w, w.h).contains(gp):
                return w
        return None

    def mouseMoveEvent(self, e):
        self._cur = e.pos()
        if self.mode == "window":
            self._hover = self._window_at(self._local_to_global(e.pos()))
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self._finish()
            self.cancelled.emit()
            return
        if self.mode == "region":
            self._start = e.pos()
            self._cur = e.pos()
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.mode == "region":
            r = self._region()
            if r and r.width() >= 24 and r.height() >= 24:
                g = r.translated(self.vr.topLeft())
                self._finish()
                self.picked.emit(g, 0)
            else:
                self._start = self._cur = None
                self.update()
        elif self._hover:
            h = self._hover
            self._finish()
            self.picked.emit(QRect(h.x, h.y, h.w, h.h), h.wid)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._finish()
            self.cancelled.emit()

    # -------------------------------------------------------------- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.bg)
        p.fillRect(self.rect(), QColor(0, 0, 0, 140))
        r = self._region()
        if r:
            p.drawPixmap(r, self.bg, r)
            p.setPen(QPen(QColor("#ff4d6d"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            label = f"{r.width()} x {r.height()}"
            if self.mode == "window" and self._hover:
                label = f"{self._hover.title[:48]}   {label}"
            f = QFont(p.font())
            f.setPixelSize(14)
            f.setBold(True)
            p.setFont(f)
            tw = p.fontMetrics().horizontalAdvance(label) + 16
            box = QRect(r.left(), max(0, r.top() - 26), tw, 22)
            p.fillRect(box, QColor("#ff4d6d"))
            p.setPen(Qt.white)
            p.drawText(box, Qt.AlignCenter, label)
        else:
            hint = ("Drag to select the area to record  -  Esc to cancel" if self.mode == "region"
                    else "Click the window to record  -  Esc to cancel")
            f = QFont(p.font())
            f.setPixelSize(18)
            p.setFont(f)
            p.setPen(Qt.white)
            p.drawText(self.rect(), Qt.AlignHCenter | Qt.AlignTop, "\n" + hint)
        p.end()


class Countdown(QWidget):
    """Big 3-2-1 shown over the capture area before recording starts."""
    done = pyqtSignal()

    def __init__(self, seconds: int, center: QPoint):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.X11BypassWindowManagerHint)
        self.left = seconds
        self.setFixedSize(170, 170)
        self.move(center - QPoint(85, 85))
        if x11util.compositor_running():
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        else:
            self.setMask(QRegion(0, 0, 170, 170, QRegion.Ellipse))
        self._t = QTimer(self)
        self._t.setInterval(1000)
        self._t.timeout.connect(self._tick)

    def begin(self):
        self.show()
        self._t.start()

    def _tick(self):
        self.left -= 1
        if self.left <= 0:
            self._t.stop()
            self.hide()
            self.deleteLater()
            self.done.emit()
        else:
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(20, 22, 28, 235))
        p.setPen(QPen(QColor("#ff4d6d"), 5))
        p.drawEllipse(QRectF(6, 6, 158, 158))
        f = QFont(p.font())
        f.setPixelSize(96)
        f.setBold(True)
        p.setFont(f)
        p.setPen(Qt.white)
        p.drawText(self.rect(), Qt.AlignCenter, str(self.left))
        p.end()
