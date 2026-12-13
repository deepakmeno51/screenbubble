"""Main window of ScreenBubble."""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime
from typing import Optional

from PyQt5.QtCore import QRect, QSettings, QStandardPaths, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QCheckBox, QColorDialog,
                             QComboBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
                             QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QMainWindow, QMenu,
                             QMessageBox, QPushButton, QSlider, QSpinBox, QStackedWidget,
                             QSystemTrayIcon, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import APP_NAME, __version__, audio, x11util
from .camera import CameraThread, list_cameras
from .capture import Countdown, Selector, grab_desktop, normalize_rect, screens, virtual_rect
from .hotkeys import HotkeyManager
from .overlay import CORNERS, BubbleWindow
from .recorder import QUALITY, RecordParams, Recorder, find_ffmpeg, video_encoder_for
from .shapes import BORDER_STYLES, SHAPES, BubbleConfig, render_icon

ICON_PATH = os.path.join(os.path.dirname(__file__), "icon.svg")

STYLE = """
* { font-size: 13px; }
QMainWindow, QWidget#root { background: #15171d; }
QWidget { color: #e8eaf0; }
QTabWidget::pane { border: 1px solid #2a2e39; border-radius: 8px; top: -1px; background: #1b1e26; }
QTabBar::tab { background: transparent; padding: 9px 18px; color: #9aa1b2; border: none; }
QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #ff4d6d; }
QGroupBox { border: 1px solid #2a2e39; border-radius: 8px; margin-top: 14px; padding: 12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #9aa1b2; }
QComboBox, QSpinBox, QLineEdit, QKeySequenceEdit { background: #232733; border: 1px solid #323847;
    border-radius: 6px; padding: 5px 8px; min-height: 18px; }
QComboBox QAbstractItemView { background: #232733; selection-background-color: #ff4d6d; border: 1px solid #323847; }
QPushButton { background: #2a2f3d; border: 1px solid #3a4152; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: #343a4b; }
QPushButton:disabled { color: #666d7e; background: #20242e; }
QToolButton { background: #232733; border: 1px solid #323847; border-radius: 8px; }
QToolButton:hover { background: #2d3242; }
QToolButton:checked { background: #3a2230; border: 2px solid #ff4d6d; }
QSlider::groove:horizontal { height: 4px; background: #323847; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ff4d6d; border-radius: 2px; }
QSlider::handle:horizontal { background: #ff4d6d; width: 14px; margin: -6px 0; border-radius: 7px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a5166; background: #232733; }
QCheckBox::indicator:checked { background: #ff4d6d; border-color: #ff4d6d; image: url(%CHECK%); }
QPushButton#mode { padding: 12px 8px; border-radius: 8px; }
QPushButton#mode:checked { background: #3a2230; border: 2px solid #ff4d6d; }
QPushButton#record { background: #e5334f; border: none; font-size: 15px; font-weight: 600; padding: 13px; border-radius: 10px; color: white; }
QPushButton#record:hover { background: #f0455f; }
QPushButton#record[recording="true"] { background: #3a4152; }
QLabel#timer { font-size: 22px; font-weight: 600; }
QLabel#hint { color: #8a91a3; }
"""

STYLE = STYLE.replace("%CHECK%", os.path.join(os.path.dirname(__file__), "check.svg").replace("\\", "/"))

HOTKEY_DEFAULTS = {"toggle": "Ctrl+Alt+R", "pause": "Ctrl+Alt+P", "bubble": "Ctrl+Alt+B"}


def _fmt_time(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


class ColorButton(QPushButton):
    def __init__(self, color: str):
        super().__init__()
        self.setFixedSize(54, 28)
        self.set_color(color)

    def set_color(self, color: str):
        self.color = color
        self.setStyleSheet(f"QPushButton {{ background: {color}; border: 2px solid #3a4152; border-radius: 6px; }}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(QIcon(ICON_PATH))
        self.s = QSettings("ScreenBubble", "ScreenBubble")
        self.region: Optional[QRect] = None
        self._loading = True
        self._params: Optional[RecordParams] = None
        self._countdown: Optional[Countdown] = None
        self._last_file = ""

        try:
            cfg = BubbleConfig.from_dict(json.loads(self.s.value("bubble", "{}")))
        except Exception:
            cfg = BubbleConfig()
        self.cfg = cfg
        self.bubble = BubbleWindow(self.cfg)
        self.bubble.configChanged.connect(self._bubble_changed)
        self.bubble.hideRequested.connect(lambda: self.cb_webcam.setChecked(False))
        self.bubble.set_menu_hook(self._bubble_menu_hook)
        self.cam: Optional[CameraThread] = None

        self.recorder = Recorder(self)
        self.recorder.error.connect(self._on_error)
        self.recorder.finished.connect(self._on_finished)
        self.recorder.stateChanged.connect(self._on_state)

        self.hotkeys = HotkeyManager(self)
        self.hotkeys.triggered.connect(self._on_hotkey)

        self._build_ui()
        self._build_tray()
        self._load_settings()
        self._loading = False
        self._on_state("idle")
        self._apply_hotkeys()
        self._sync_camera()

        self.tick = QTimer(self)
        self.tick.setInterval(250)
        self.tick.timeout.connect(self._tick)
        self.tick.start()

    # =================================================================== UI
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)

        tabs = QTabWidget()
        tabs.addTab(self._tab_capture(), "Capture")
        tabs.addTab(self._tab_webcam(), "Webcam")
        tabs.addTab(self._tab_output(), "Audio && Output")
        outer.addWidget(tabs, 1)

        # record bar
        bar = QHBoxLayout()
        self.btn_record = QPushButton("Start recording")
        self.btn_record.setObjectName("record")
        self.btn_record.setCursor(Qt.PointingHandCursor)
        self.btn_record.clicked.connect(self._record_clicked)
        self.btn_pause = QPushButton("Pause")
        self.btn_pause.setMinimumHeight(44)
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.lbl_timer = QLabel("00:00")
        self.lbl_timer.setObjectName("timer")
        self.lbl_timer.setMinimumWidth(70)
        bar.addWidget(self.btn_record, 1)
        bar.addWidget(self.btn_pause)
        bar.addWidget(self.lbl_timer)
        outer.addLayout(bar)

        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("hint")
        self.lbl_status.setWordWrap(True)
        outer.addWidget(self.lbl_status)

        self.result_row = QWidget()
        rr = QHBoxLayout(self.result_row)
        rr.setContentsMargins(0, 0, 0, 0)
        b1, b2 = QPushButton("Open video"), QPushButton("Show in folder")
        b1.clicked.connect(lambda: self._xdg(self._last_file))
        b2.clicked.connect(lambda: self._xdg(os.path.dirname(self._last_file)))
        rr.addWidget(b1)
        rr.addWidget(b2)
        rr.addStretch(1)
        self.result_row.hide()
        outer.addWidget(self.result_row)
        for fl in self.findChildren(QFormLayout):
            fl.setVerticalSpacing(11)
        self.resize(560, 740)

    # ---- capture tab
    def _tab_capture(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(12)

        modes = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_btns: dict[str, QPushButton] = {}
        for key, label in (("screen", "Full screen"), ("window", "Window"), ("region", "Region")):
            b = QPushButton(label)
            b.setObjectName("mode")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.mode_group.addButton(b)
            self.mode_btns[key] = b
            modes.addWidget(b)
            b.clicked.connect(self._mode_changed)
        v.addLayout(modes)

        self.stack = QStackedWidget()
        # screen page
        p1 = QWidget()
        f1 = QFormLayout(p1)
        self.combo_screen = QComboBox()
        self.combo_screen.currentIndexChanged.connect(self._save)
        f1.addRow("Screen", self.combo_screen)
        # window page
        p2 = QWidget()
        f2 = QVBoxLayout(p2)
        self.combo_window = QComboBox()
        self.combo_window.currentIndexChanged.connect(self._save)
        f2.addWidget(self.combo_window)
        wr = QHBoxLayout()
        bp = QPushButton("Click a window...")
        bp.clicked.connect(lambda: self._pick("window"))
        br = QPushButton("Refresh list")
        br.clicked.connect(self._refresh_windows)
        wr.addWidget(bp)
        wr.addWidget(br)
        f2.addLayout(wr)
        hint = QLabel("The recording captures the area the window covers right now. "
                      "The window is brought to the front when recording starts.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        f2.addWidget(hint)
        # region page
        p3 = QWidget()
        f3 = QVBoxLayout(p3)
        self.lbl_region = QLabel("No area selected yet")
        bs = QPushButton("Select area...")
        bs.clicked.connect(lambda: self._pick("region"))
        f3.addWidget(self.lbl_region)
        f3.addWidget(bs)
        f3.addStretch(1)
        for p in (p1, p2, p3):
            self.stack.addWidget(p)
        v.addWidget(self.stack)

        g = QGroupBox("Video")
        fl = QFormLayout(g)
        self.combo_fps = QComboBox()
        for f in (15, 24, 30, 60):
            self.combo_fps.addItem(f"{f} fps", f)
        self.combo_fps.currentIndexChanged.connect(self._save)
        self.cb_cursor = QCheckBox("Show mouse cursor")
        self.cb_cursor.toggled.connect(self._save)
        fl.addRow("Frame rate", self.combo_fps)
        fl.addRow("", self.cb_cursor)
        v.addWidget(g)
        v.addStretch(1)
        return w

    # ---- webcam tab
    def _tab_webcam(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(10)

        top = QHBoxLayout()
        self.cb_webcam = QCheckBox("Show webcam bubble")
        self.cb_webcam.toggled.connect(self._webcam_toggled)
        top.addWidget(self.cb_webcam)
        top.addStretch(1)
        v.addLayout(top)
        self.combo_cam = QComboBox()
        self.combo_cam.currentIndexChanged.connect(self._camera_changed)
        v.addWidget(self.combo_cam)

        g = QGroupBox("Shape")
        grid = QGridLayout(g)
        grid.setSpacing(6)
        self.shape_btns: dict[str, QToolButton] = {}
        self.shape_group = QButtonGroup(self)
        self.shape_group.setExclusive(True)
        for i, name in enumerate(SHAPES):
            b = QToolButton()
            b.setCheckable(True)
            b.setToolTip(name)
            b.setFixedSize(58, 58)
            b.setIcon(QIcon(QPixmap.fromImage(render_icon(name, 44))))
            b.setIconSize(b.size() * 0.75)
            b.clicked.connect(lambda _=False, n=name: self._ui_to_cfg(shape=n))
            self.shape_group.addButton(b)
            self.shape_btns[name] = b
            grid.addWidget(b, i // 6, i % 6)
        v.addWidget(g)

        g2 = QGroupBox("Border and look")
        fl = QFormLayout(g2)
        self.combo_border = QComboBox()
        self.combo_border.addItems(BORDER_STYLES)
        self.combo_border.currentTextChanged.connect(lambda t: self._ui_to_cfg(border_style=t))
        self.sl_width = QSlider(Qt.Horizontal)
        self.sl_width.setRange(0, 24)
        self.sl_width.valueChanged.connect(lambda x: self._ui_to_cfg(border_width=x))
        cr = QHBoxLayout()
        self.btn_c1, self.btn_c2 = ColorButton("#ff4d6d"), ColorButton("#7c4dff")
        self.btn_c1.clicked.connect(lambda: self._pick_color(1))
        self.btn_c2.clicked.connect(lambda: self._pick_color(2))
        cr.addWidget(self.btn_c1)
        cr.addWidget(self.btn_c2)
        cr.addStretch(1)
        self.sl_size = QSlider(Qt.Horizontal)
        self.sl_size.setRange(90, 900)
        self.sl_size.valueChanged.connect(lambda x: self._ui_to_cfg(size=x))
        opts = QHBoxLayout()
        self.cb_shadow = QCheckBox("Drop shadow")
        self.cb_mirror = QCheckBox("Mirror image")
        self.cb_shadow.toggled.connect(lambda x: self._ui_to_cfg(shadow=x))
        self.cb_mirror.toggled.connect(lambda x: self._ui_to_cfg(mirror=x))
        opts.addWidget(self.cb_shadow)
        opts.addWidget(self.cb_mirror)
        opts.addStretch(1)
        fl.addRow("Border style", self.combo_border)
        fl.addRow("Border width", self.sl_width)
        fl.addRow("Colors", cr)
        fl.addRow("Size", self.sl_size)
        fl.addRow("", opts)
        v.addWidget(g2)

        g3 = QGroupBox("Position")
        pl = QVBoxLayout(g3)
        row = QHBoxLayout()
        for name in CORNERS:
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, n=name: self._snap_now(n))
            row.addWidget(b)
        pl.addLayout(row)
        ar = QHBoxLayout()
        self.cb_automove = QCheckBox("When recording starts, bring the bubble into the capture area at")
        self.cb_automove.toggled.connect(self._save)
        self.combo_corner = QComboBox()
        self.combo_corner.addItems(list(CORNERS))
        self.combo_corner.currentIndexChanged.connect(self._save)
        pl.addWidget(self.cb_automove)
        pl.addWidget(self.combo_corner)
        tip = QLabel("Drag the bubble anywhere, even while recording. Wheel = resize, "
                     "double-click = next shape, right-click = more options.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        pl.addWidget(tip)
        v.addWidget(g3)
        v.addStretch(1)
        return w

    # ---- audio & output tab
    def _tab_output(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(12)

        ga = QGroupBox("Audio")
        fa = QFormLayout(ga)
        self.cb_mic = QCheckBox("Microphone")
        self.combo_mic = QComboBox()
        self.cb_sys = QCheckBox("Computer sound")
        self.combo_sys = QComboBox()
        for cb, combo in ((self.cb_mic, self.combo_mic), (self.cb_sys, self.combo_sys)):
            cb.toggled.connect(combo.setEnabled)
            cb.toggled.connect(self._save)
            combo.currentIndexChanged.connect(self._save)
        self._fill_audio()
        br = QPushButton("Refresh devices")
        br.clicked.connect(self._fill_audio)
        fa.addRow(self.cb_mic, self.combo_mic)
        fa.addRow(self.cb_sys, self.combo_sys)
        fa.addRow("", br)
        self.lbl_audio = QLabel("")
        self.lbl_audio.setObjectName("hint")
        self.lbl_audio.setWordWrap(True)
        fa.addRow("", self.lbl_audio)
        self._update_audio_hint()
        v.addWidget(ga)

        go = QGroupBox("Output")
        fo = QFormLayout(go)
        row = QHBoxLayout()
        self.ed_dir = QLineEdit()
        self.ed_dir.setReadOnly(True)
        bb = QPushButton("Browse...")
        bb.clicked.connect(self._browse)
        row.addWidget(self.ed_dir, 1)
        row.addWidget(bb)
        self.combo_fmt = QComboBox()
        self.combo_fmt.addItems(["mp4", "mkv", "webm"])
        self.combo_fmt.setToolTip("mp4: most compatible, needs an H.264 decoder in your player.\n"
                                  "webm: VP9 + Opus, plays in browsers and in GStreamer players without extra codecs.\n"
                                  "mkv: H.264 in a Matroska container.")
        self.combo_quality = QComboBox()
        self.combo_quality.addItems(list(QUALITY))
        self.spin_count = QSpinBox()
        self.spin_count.setRange(0, 10)
        self.spin_count.setSuffix(" s")
        for c in (self.combo_fmt, self.combo_quality):
            c.currentIndexChanged.connect(self._save)
        self.spin_count.valueChanged.connect(self._save)
        fo.addRow("Folder", row)
        fo.addRow("Format", self.combo_fmt)
        fo.addRow("Quality", self.combo_quality)
        fo.addRow("Countdown", self.spin_count)
        v.addWidget(go)

        gh = QGroupBox("Global hotkeys (work while this window is hidden)")
        fh = QFormLayout(gh)
        self.hk_edits: dict[str, QKeySequenceEdit] = {}
        for key, label in (("toggle", "Start / stop"), ("pause", "Pause / resume"), ("bubble", "Show / hide webcam")):
            e = QKeySequenceEdit()
            e.keySequenceChanged.connect(self._hotkey_edited)
            self.hk_edits[key] = e
            fh.addRow(label, e)
        self.lbl_hk = QLabel("")
        self.lbl_hk.setObjectName("hint")
        fh.addRow("", self.lbl_hk)
        v.addWidget(gh)
        v.addStretch(1)
        return w

    # ================================================================ tray
    def _build_tray(self):
        self.tray = QSystemTrayIcon(QIcon(ICON_PATH), self)
        self.tray.setToolTip(APP_NAME)
        m = QMenu()
        self.act_show = m.addAction("Show window")
        self.act_show.triggered.connect(self._show_main)
        self.act_rec = m.addAction("Start recording")
        self.act_rec.triggered.connect(self._record_clicked)
        self.act_pause = m.addAction("Pause")
        self.act_pause.triggered.connect(self.toggle_pause)
        m.addSeparator()
        m.addAction("Quit").triggered.connect(self.close)
        self.tray.setContextMenu(m)
        self._tray_menu = m
        self.tray.activated.connect(lambda r: self._show_main() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def _show_main(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ============================================================= settings
    def _load_settings(self):
        s = self.s
        mode = s.value("mode", "screen")
        self.mode_btns.get(mode, self.mode_btns["screen"]).setChecked(True)
        self.stack.setCurrentIndex(["screen", "window", "region"].index(mode) if mode in ("screen", "window", "region") else 0)
        self._fill_screens()
        self.combo_screen.setCurrentIndex(min(int(s.value("screen_idx", 0)), self.combo_screen.count() - 1))
        self._refresh_windows()
        reg = s.value("region", "")
        if reg:
            try:
                x, y, w, h = (int(i) for i in reg.split(","))
                self.region = QRect(x, y, w, h)
            except ValueError:
                self.region = None
        self._update_region_label()
        self.combo_fps.setCurrentIndex(max(0, self.combo_fps.findData(int(s.value("fps", 30)))))
        self.cb_cursor.setChecked(s.value("cursor", "true") == "true")
        self.cb_webcam.setChecked(s.value("webcam", "true") == "true")
        self._fill_cameras(s.value("camera", ""))
        self._cfg_to_ui()
        self.cb_automove.setChecked(s.value("automove", "true") == "true")
        self.combo_corner.setCurrentText(s.value("corner", "Bottom right"))
        self.cb_mic.setChecked(s.value("mic_on", "false") == "true")
        self.cb_sys.setChecked(s.value("sys_on", "false") == "true")
        for cb, combo, key in ((self.cb_mic, self.combo_mic, "mic_name"), (self.cb_sys, self.combo_sys, "sys_name")):
            combo.setEnabled(cb.isChecked())
            i = combo.findData(s.value(key, ""))
            if i >= 0:
                combo.setCurrentIndex(i)
        movies = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation) or os.path.expanduser("~/Videos")
        self.out_dir = s.value("out_dir", os.path.join(movies, "ScreenBubble"))
        self.ed_dir.setText(self.out_dir)
        self.combo_fmt.setCurrentText(s.value("fmt", "mp4"))
        self.combo_quality.setCurrentText(s.value("quality", "Medium"))
        self.spin_count.setValue(int(s.value("countdown", 3)))
        for k, e in self.hk_edits.items():
            e.setKeySequence(QKeySequence(s.value(f"hk_{k}", HOTKEY_DEFAULTS[k])))

    def _save(self, *_):
        if self._loading:
            return
        s = self.s
        mode = next((k for k, b in self.mode_btns.items() if b.isChecked()), "screen")
        s.setValue("mode", mode)
        s.setValue("screen_idx", self.combo_screen.currentIndex())
        s.setValue("fps", self.combo_fps.currentData())
        s.setValue("cursor", "true" if self.cb_cursor.isChecked() else "false")
        s.setValue("webcam", "true" if self.cb_webcam.isChecked() else "false")
        s.setValue("camera", self.combo_cam.currentData() or "")
        s.setValue("bubble", json.dumps(self.cfg.to_dict()))
        s.setValue("automove", "true" if self.cb_automove.isChecked() else "false")
        s.setValue("corner", self.combo_corner.currentText())
        s.setValue("mic_on", "true" if self.cb_mic.isChecked() else "false")
        s.setValue("sys_on", "true" if self.cb_sys.isChecked() else "false")
        s.setValue("mic_name", self.combo_mic.currentData() or "")
        s.setValue("sys_name", self.combo_sys.currentData() or "")
        s.setValue("out_dir", self.out_dir)
        s.setValue("fmt", self.combo_fmt.currentText())
        s.setValue("quality", self.combo_quality.currentText())
        s.setValue("countdown", self.spin_count.value())
        if self.region:
            r = self.region
            s.setValue("region", f"{r.x()},{r.y()},{r.width()},{r.height()}")
        for k, e in self.hk_edits.items():
            s.setValue(f"hk_{k}", e.keySequence().toString())

    # ======================================================== capture tab
    def _mode_changed(self):
        key = next((k for k, b in self.mode_btns.items() if b.isChecked()), "screen")
        self.stack.setCurrentIndex(["screen", "window", "region"].index(key))
        if key == "window":
            self._refresh_windows()
        self._save()

    def _fill_screens(self):
        self.combo_screen.blockSignals(True)
        self.combo_screen.clear()
        for label, rect in screens():
            self.combo_screen.addItem(label, rect)
        if self.combo_screen.count() > 1:
            self.combo_screen.addItem("All screens together", virtual_rect())
        self.combo_screen.blockSignals(False)

    def _refresh_windows(self):
        cur = self.combo_window.currentData()
        self.combo_window.blockSignals(True)
        self.combo_window.clear()
        wins = x11util.list_windows(exclude_pid=os.getpid())
        for win in wins:
            self.combo_window.addItem(win.label, win.wid)
        if not wins:
            self.combo_window.addItem("(no windows found - is a window manager running?)", 0)
        i = self.combo_window.findData(cur)
        if i >= 0:
            self.combo_window.setCurrentIndex(i)
        self.combo_window.blockSignals(False)

    def _update_region_label(self):
        r = self.region
        self.lbl_region.setText(f"Area: {r.width()} x {r.height()} at ({r.x()}, {r.y()})" if r
                                else "No area selected yet")

    def _pick(self, mode: str):
        self._was_webcam_visible = self.bubble.isVisible()
        self.bubble.hide()
        self.hide()
        QTimer.singleShot(280, lambda: self._open_selector(mode))

    def _open_selector(self, mode: str):
        bg = grab_desktop()
        wins = x11util.list_windows(stacking=True, exclude_pid=os.getpid()) if mode == "window" else []
        sel = Selector(mode, bg, wins)
        sel.picked.connect(lambda rect, wid, m=mode: self._picked(m, rect, wid))
        sel.cancelled.connect(self._restore_after_pick)
        self._selector = sel
        sel.begin()

    def _picked(self, mode: str, rect: QRect, wid: int):
        if mode == "region":
            self.region = rect
            self._update_region_label()
        else:
            info = x11util.window_info(wid)
            label = info.label if info else f"Window 0x{wid:x}"
            i = self.combo_window.findData(wid)
            if i < 0:
                self.combo_window.addItem(label, wid)
                i = self.combo_window.count() - 1
            self.combo_window.setCurrentIndex(i)
        self._save()
        self._restore_after_pick()

    def _restore_after_pick(self):
        self._show_main()
        if getattr(self, "_was_webcam_visible", False):
            self.bubble.show()

    def capture_rect(self) -> tuple[QRect, int]:
        mode = next((k for k, b in self.mode_btns.items() if b.isChecked()), "screen")
        if mode == "screen":
            return self.combo_screen.currentData(), 0
        if mode == "window":
            wid = self.combo_window.currentData()
            if not wid:
                raise ValueError("Pick a window first.")
            info = x11util.window_info(wid)
            if info is None:
                raise ValueError("That window is gone. Refresh the list or pick another one.")
            return QRect(info.x, info.y, info.w, info.h), wid
        if not self.region:
            raise ValueError("Select an area first.")
        return self.region, 0

    # ========================================================= webcam tab
    def _fill_cameras(self, wanted: str):
        self.combo_cam.blockSignals(True)
        self.combo_cam.clear()
        cams = list_cameras()
        for dev, name in cams:
            self.combo_cam.addItem(name, dev)
        if not cams:
            self.combo_cam.addItem("No webcam found", "")
        i = self.combo_cam.findData(wanted)
        self.combo_cam.setCurrentIndex(max(0, i))
        self.combo_cam.blockSignals(False)

    def _camera_changed(self):
        self._save()
        self._sync_camera(restart=True)

    def _webcam_toggled(self, on: bool):
        if self._loading:
            return
        self._save()
        self._sync_camera()

    def _sync_camera(self, restart: bool = False):
        want = self.cb_webcam.isChecked()
        if self.cam is not None and (restart or not want):
            self.cam.stop()
            self.cam = None
        if want:
            dev = self.combo_cam.currentData()
            if self.cam is None:
                if dev:
                    self.bubble.set_status("Starting camera...")
                    self.cam = CameraThread(dev, self.cfg.mirror)
                    self.cam.frame.connect(self.bubble.set_frame)
                    self.cam.status.connect(self.bubble.set_status)
                    self.cam.start()
                else:
                    self.bubble.set_status("No webcam found")
            if not self.bubble.isVisible():
                if not getattr(self, "_placed", False):
                    self.bubble.snap_to("Bottom right", self.screen().geometry(), 60)
                    self._placed = True
                self.bubble.show()
        else:
            self.bubble.hide()

    def _cfg_to_ui(self):
        c = self.cfg
        widgets = (self.combo_border, self.sl_width, self.sl_size, self.cb_shadow, self.cb_mirror)
        for w in widgets:
            w.blockSignals(True)
        self.shape_btns.get(c.shape, self.shape_btns["Circle"]).setChecked(True)
        self.combo_border.setCurrentText(c.border_style)
        self.sl_width.setValue(c.border_width)
        self.sl_size.setValue(c.size)
        self.btn_c1.set_color(c.color1)
        self.btn_c2.set_color(c.color2)
        self.cb_shadow.setChecked(c.shadow)
        self.cb_mirror.setChecked(c.mirror)
        for w in widgets:
            w.blockSignals(False)

    def _ui_to_cfg(self, **kw):
        if self._loading:
            return
        for k, v in kw.items():
            setattr(self.cfg, k, v)
        if "mirror" in kw and self.cam:
            self.cam.mirror = self.cfg.mirror
        self.bubble.apply_config(self.cfg)
        self._save()

    def _bubble_changed(self):
        """The user changed something directly on the bubble (wheel, double-click, menu)."""
        self._cfg_to_ui()
        if self.cam:
            self.cam.mirror = self.cfg.mirror
        self._save()

    def _pick_color(self, which: int):
        btn = self.btn_c1 if which == 1 else self.btn_c2
        col = QColorDialog.getColor(QColor(btn.color), self, "Border color")
        if col.isValid():
            btn.set_color(col.name())
            self._ui_to_cfg(**{"color1" if which == 1 else "color2": col.name()})

    def _snap_now(self, corner: str):
        try:
            area, _ = self.capture_rect()
        except Exception:
            area = self.screen().geometry()
        self.bubble.snap_to(corner, area)
        if not self.bubble.isVisible():
            self.cb_webcam.setChecked(True)

    # ============================================================== audio
    def _fill_audio(self):
        self.combo_mic.blockSignals(True)
        self.combo_sys.blockSignals(True)
        self.combo_mic.clear()
        self.combo_sys.clear()
        # The two "default" entries always exist, so recording works even if listing devices fails.
        self.combo_mic.addItem("Default microphone", audio.DEFAULT_MIC)
        self.combo_sys.addItem("Default computer sound (what you hear)", audio.DEFAULT_SYSTEM)
        for sr in audio.list_sources():
            if sr.monitor:
                self.combo_sys.addItem(sr.description, sr.name)
            else:
                self.combo_mic.addItem(sr.description, sr.name)
        self.combo_mic.blockSignals(False)
        self.combo_sys.blockSignals(False)
        for cb, combo in ((self.cb_mic, self.combo_mic), (self.cb_sys, self.combo_sys)):
            combo.setEnabled(cb.isChecked())

    def _update_audio_hint(self):
        ff = find_ffmpeg() or ""
        if audio.audio_possible(ff):
            self.lbl_audio.setText("")
            self.lbl_audio.hide()
        else:
            self.lbl_audio.setText(audio.diagnose() + " Without it, recordings have no sound.")
            self.lbl_audio.show()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Choose output folder", self.out_dir)
        if d:
            self.out_dir = d
            self.ed_dir.setText(d)
            self._save()

    # ============================================================ hotkeys
    def _hotkey_edited(self, *_):
        if self._loading:
            return
        # keep only the first chord of the sequence
        for e in self.hk_edits.values():
            seq = e.keySequence()
            if seq.count() > 1:
                e.setKeySequence(QKeySequence(seq[0]))
        self._save()
        self._apply_hotkeys()

    def _apply_hotkeys(self):
        self.hotkeys.set_bindings({k: e.keySequence().toString() for k, e in self.hk_edits.items()})
        self.lbl_hk.setText(self.hotkeys.error)
        self.lbl_hk.setVisible(bool(self.hotkeys.error))

    def _on_hotkey(self, action: str):
        if action == "toggle":
            self._record_clicked()
        elif action == "pause":
            self.toggle_pause()
        elif action == "bubble":
            self.cb_webcam.setChecked(not self.cb_webcam.isChecked())

    # ========================================================= recording
    def _bubble_menu_hook(self, menu: QMenu):
        st = self.recorder.state
        if st == "idle":
            menu.addAction("Start recording").triggered.connect(self._record_clicked)
        elif st in ("recording", "paused"):
            menu.addAction("Stop recording").triggered.connect(self._record_clicked)
            menu.addAction("Resume" if st == "paused" else "Pause").triggered.connect(self.toggle_pause)

    def _record_clicked(self):
        st = self.recorder.state
        if st in ("recording", "paused"):
            self.recorder.stop()
        elif st == "idle" and self._countdown is None:
            self.start_recording()

    def toggle_pause(self):
        if self.recorder.state == "recording":
            self.recorder.pause()
        elif self.recorder.state == "paused":
            self.recorder.resume()

    def start_recording(self):
        self.result_row.hide()
        enc = video_encoder_for(self.combo_fmt.currentText())
        ffmpeg = find_ffmpeg(enc)
        if not ffmpeg:
            QMessageBox.critical(self, APP_NAME, f"No usable ffmpeg was found (it must support x11grab and {enc}).\n"
                                 "Pick another format on the Audio && Output tab, or re-run install.sh.")
            return
        try:
            rect, wid = self.capture_rect()
        except ValueError as exc:
            QMessageBox.information(self, APP_NAME, str(exc))
            return
        rect = normalize_rect(rect)
        mic = self.combo_mic.currentData() if self.cb_mic.isChecked() else ""
        sysa = self.combo_sys.currentData() if self.cb_sys.isChecked() else ""
        if (mic or sysa) and not audio.audio_possible(ffmpeg):
            QMessageBox.warning(self, APP_NAME, audio.diagnose() + "\n\nRecording without sound.")
            mic = sysa = ""
        fmt = self.combo_fmt.currentText()
        os.makedirs(self.out_dir, exist_ok=True)
        out = os.path.join(self.out_dir, datetime.now().strftime(f"ScreenBubble_%Y-%m-%d_%H-%M-%S.{fmt}"))
        self._params = RecordParams(rect=rect, out_path=out, ffmpeg=ffmpeg, fps=int(self.combo_fps.currentData()),
                                    cursor=self.cb_cursor.isChecked(), mic=mic or "", system=sysa or "",
                                    quality=self.combo_quality.currentText(), fmt=fmt)
        self._target_wid = wid
        self._save()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()
        if wid:
            x11util.raise_window(wid)
        if self.cb_webcam.isChecked() and self.cb_automove.isChecked() and self.bubble.isVisible():
            if not rect.contains(self.bubble.bubble_rect().center()):
                self.bubble.snap_to(self.combo_corner.currentText(), rect)
        secs = self.spin_count.value()
        if secs > 0:
            self._countdown = Countdown(secs, rect.center())
            self._countdown.done.connect(self._begin)
            self._countdown.begin()
        else:
            QTimer.singleShot(450, self._begin)

    def _begin(self):
        self._countdown = None
        p = self._params
        if self._target_wid:                       # window may have moved while we counted down
            info = x11util.window_info(self._target_wid)
            if info:
                p.rect = normalize_rect(QRect(info.x, info.y, info.w, info.h))
        if not self.recorder.start(p):
            self._show_main()

    def _tick(self):
        st = self.recorder.state
        if st in ("recording", "paused"):
            t = _fmt_time(self.recorder.elapsed())
            self.lbl_timer.setText(t)
            self.tray.setToolTip(f"{APP_NAME} - {'paused' if st == 'paused' else 'recording'} {t}")
        # Keep the bubble above everything else, as some window managers push it back.
        if self.bubble.isVisible() and st in ("recording", "paused"):
            self.bubble.raise_()

    def _on_state(self, st: str):
        rec = st in ("recording", "paused")
        self.btn_record.setText("Stop recording" if rec else "Start recording")
        self.btn_record.setProperty("recording", rec)
        self.btn_record.style().unpolish(self.btn_record)
        self.btn_record.style().polish(self.btn_record)
        self.btn_record.setEnabled(st != "finalizing")
        self.btn_pause.setEnabled(rec)
        self.btn_pause.setText("Resume" if st == "paused" else "Pause")
        self.act_rec.setText("Stop recording" if rec else "Start recording")
        self.act_pause.setEnabled(rec)
        self.act_pause.setText("Resume" if st == "paused" else "Pause")
        if st == "recording":
            self.lbl_status.setText("Recording... move the webcam bubble any time. Use the hotkey, tray icon "
                                    "or right-click the bubble to stop.")
        elif st == "paused":
            self.lbl_status.setText("Paused.")
        elif st == "finalizing":
            self.lbl_status.setText("Saving video...")
        if st == "idle":
            self.tray.setToolTip(APP_NAME)

    def _on_finished(self, path: str):
        self._last_file = path
        self.lbl_status.setText(f"Saved: {path}")
        self.result_row.show()
        self.lbl_timer.setText("00:00")
        self._show_main()
        self.tray.showMessage(APP_NAME, f"Saved {os.path.basename(path)}", QSystemTrayIcon.Information, 4000)

    def _on_error(self, msg: str):
        self.lbl_timer.setText("00:00")
        self._show_main()
        self.lbl_status.setText("")
        QMessageBox.critical(self, APP_NAME, msg)

    @staticmethod
    def _xdg(path: str):
        if path:
            try:
                subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    # ============================================================= quit
    def closeEvent(self, e):
        if self.recorder.state in ("recording", "paused"):
            r = QMessageBox.question(self, APP_NAME, "A recording is in progress. Stop it and quit?")
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.recorder.stop()
            # give the finalizer a moment so the file is written
            t0 = time.monotonic()
            while self.recorder.state == "finalizing" and time.monotonic() - t0 < 20:
                QApplication.processEvents()
                time.sleep(0.05)
        self._save()
        self.hotkeys.stop()
        if self.cam:
            self.cam.stop()
        self.bubble.close()
        self.tray.hide()
        e.accept()
        QApplication.quit()
