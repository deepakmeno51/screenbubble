"""Webcam access (V4L2 through OpenCV) running in its own thread."""
from __future__ import annotations

import glob
import os
import time

import cv2
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QImage


def list_cameras() -> list[tuple[str, str]]:
    """Return [(device_path, human_name)] for real capture nodes (skips metadata nodes)."""
    found = []
    nodes = glob.glob("/sys/class/video4linux/video*")
    nodes.sort(key=lambda p: int(p.rsplit("video", 1)[1]) if p.rsplit("video", 1)[1].isdigit() else 999)
    for node in nodes:
        base = os.path.basename(node)
        dev = f"/dev/{base}"
        try:
            with open(os.path.join(node, "index")) as fh:
                if fh.read().strip() != "0":
                    continue
        except OSError:
            pass
        try:
            with open(os.path.join(node, "name")) as fh:
                name = fh.read().strip() or base
        except OSError:
            name = base
        if os.path.exists(dev):
            found.append((dev, f"{name} ({dev})"))
    return found


class CameraThread(QThread):
    frame = pyqtSignal(QImage)
    status = pyqtSignal(str)

    MAX_WIDTH = 960

    def __init__(self, device: str, mirror: bool = True, parent=None):
        super().__init__(parent)
        self.device = device
        self.mirror = mirror
        self._running = True

    def stop(self):
        self._running = False
        self.wait(3000)

    def _open(self):
        cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            return None
        # MJPG gives 30 fps at 720p on nearly every webcam; raw YUYV is often limited to ~10 fps.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def run(self):
        cap = self._open()
        if cap is None:
            self.status.emit("Camera unavailable\n(in use or no permission)")
            return
        self.status.emit("")
        failures = 0
        while self._running:
            ok, img = cap.read()
            if not ok or img is None:
                failures += 1
                if failures > 40:
                    self.status.emit("Camera stopped responding")
                    break
                time.sleep(0.03)
                continue
            failures = 0
            h, w = img.shape[:2]
            if w > self.MAX_WIDTH:
                img = cv2.resize(img, (self.MAX_WIDTH, int(h * self.MAX_WIDTH / w)), interpolation=cv2.INTER_AREA)
                h, w = img.shape[:2]
            if self.mirror:
                img = cv2.flip(img, 1)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            self.frame.emit(QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy())
        cap.release()
