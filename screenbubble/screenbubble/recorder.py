"""Recording engine: ffmpeg (x11grab + libx264) with audio piped in from parec.

Pause/resume is implemented with segments: pausing finishes the current segment,
resuming starts a new one, and stopping joins all segments losslessly (stream copy).
"""
from __future__ import annotations

import os
import shutil
import sys
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from PyQt5.QtCore import QObject, QRect, QTimer, pyqtSignal

QUALITY = {                    # name: (x264 preset, crf)
    "Low (small files)": ("ultrafast", 30),
    "Medium": ("veryfast", 24),
    "High": ("fast", 19),
}


WEBM_CRF = {"Low (small files)": 38, "Medium": 33, "High": 28}


def video_encoder_for(fmt: str) -> str:
    return "libvpx-vp9" if fmt == "webm" else "libx264"


def find_ffmpeg(encoder: str = "libx264") -> Optional[str]:
    """Prefer a system ffmpeg that can do x11grab + the needed encoder; fall back to the bundled one."""
    candidates = []
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        candidates.append(sys_ff)
    try:
        import imageio_ffmpeg
        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    for ff in candidates:
        if _supports(ff, encoder):
            return ff
    return None


def _supports(ff: str, encoder: str = "libx264") -> bool:
    try:
        dev = subprocess.run([ff, "-hide_banner", "-devices"], capture_output=True, text=True, timeout=8)
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=8)
        ok = "x11grab" in dev.stdout and encoder in enc.stdout
        if encoder == "libvpx-vp9":
            ok = ok and "libopus" in enc.stdout
        return ok
    except Exception:
        return False


def ffmpeg_has_pulse(ff: str) -> bool:
    try:
        dev = subprocess.run([ff, "-hide_banner", "-devices"], capture_output=True, text=True, timeout=8)
        return any(l.split()[:2] and "D" in l.split()[0] and l.split()[1] == "pulse"
                   for l in dev.stdout.splitlines() if len(l.split()) >= 2)
    except Exception:
        return False


def audio_backend(ff: str) -> str:
    """'parec' (pipe), 'pulse' (ffmpeg reads PulseAudio itself) or '' (no way to record audio)."""
    from . import audio, pa_record
    if audio.have_parec():
        return "parec"
    if pa_record.available():
        return "pasimple"
    if ffmpeg_has_pulse(ff):
        return "pulse"
    return ""


@dataclass
class RecordParams:
    rect: QRect
    out_path: str
    ffmpeg: str
    fps: int = 30
    cursor: bool = True
    mic: str = ""
    system: str = ""
    quality: str = "Medium"
    fmt: str = "mp4"


class Recorder(QObject):
    error = pyqtSignal(str)
    finished = pyqtSignal(str)          # final file path
    stateChanged = pyqtSignal(str)      # "idle" | "recording" | "paused" | "finalizing"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self._params: Optional[RecordParams] = None
        self._tmp = ""
        self._segments: list[str] = []
        self._ff: Optional[subprocess.Popen] = None
        self._backend = ""
        self._parecs: list[subprocess.Popen] = []
        self._fifos: list[str] = []
        self._log_path = ""
        self._acc = 0.0
        self._seg_t0 = 0.0
        self._watch = QTimer(self)
        self._watch.setInterval(700)
        self._watch.timeout.connect(self._check_alive)

    # ---------------------------------------------------------------- public
    def elapsed(self) -> float:
        if self.state == "recording":
            return self._acc + time.monotonic() - self._seg_t0
        return self._acc

    def start(self, params: RecordParams) -> bool:
        if self.state != "idle":
            return False
        self._params = params
        self._acc = 0.0
        self._segments = []
        base = os.path.join(os.path.expanduser("~"), ".cache", "screenbubble")
        os.makedirs(base, exist_ok=True)
        self._tmp = tempfile.mkdtemp(prefix="rec-", dir=base)
        return self._start_segment()

    def pause(self):
        if self.state == "recording":
            self._acc += time.monotonic() - self._seg_t0
            self._stop_segment()
            self._set_state("paused")

    def resume(self):
        if self.state == "paused":
            self._start_segment()

    def stop(self):
        if self.state == "recording":
            self._acc += time.monotonic() - self._seg_t0
            self._stop_segment()
        if self.state in ("recording", "paused"):
            self._set_state("finalizing")
            threading.Thread(target=self._finalize, daemon=True).start()

    # --------------------------------------------------------------- helpers
    def _set_state(self, s: str):
        self.state = s
        self.stateChanged.emit(s)

    def _build_cmd(self, seg: str, fifos: list[str]) -> list[str]:
        p = self._params
        r = p.rect
        preset, crf = QUALITY.get(p.quality, QUALITY["Medium"])
        display = os.environ.get("DISPLAY", ":0")
        cmd = [p.ffmpeg, "-hide_banner", "-loglevel", "warning", "-y",
               "-thread_queue_size", "1024", "-f", "x11grab", "-framerate", str(p.fps),
               "-draw_mouse", "1" if p.cursor else "0",
               "-video_size", f"{r.width()}x{r.height()}", "-i", f"{display}+{r.x()},{r.y()}"]
        for fifo in fifos:
            if self._backend == "pulse":
                cmd += ["-thread_queue_size", "1024", "-use_wallclock_as_timestamps", "1",
                        "-f", "pulse", "-ar", "48000", "-ac", "2", "-i", fifo]
            else:
                cmd += ["-thread_queue_size", "4096", "-use_wallclock_as_timestamps", "1",
                        "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", fifo]
        if p.fmt == "webm":
            cmd += ["-vf", f"setpts=PTS-STARTPTS,fps={p.fps},format=yuv420p",
                    "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1",
                    "-threads", str(max(2, min(8, os.cpu_count() or 4))),
                    "-b:v", "0", "-crf", str(WEBM_CRF.get(p.quality, 33)), "-g", str(p.fps * 2)]
        else:
            cmd += ["-vf", f"setpts=PTS-STARTPTS,fps={p.fps},format=yuv420p",
                    "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-g", str(p.fps * 2)]
        if len(fifos) == 0:
            cmd += ["-an"]
        elif len(fifos) == 1:
            cmd += ["-map", "0:v", "-map", "1:a", "-af", "asetpts=PTS-STARTPTS,aresample=async=1:min_hard_comp=0.25"]
        else:
            cmd += ["-filter_complex",
                    "[1:a]asetpts=PTS-STARTPTS,aresample=async=1:min_hard_comp=0.25[a1];"
                    "[2:a]asetpts=PTS-STARTPTS,aresample=async=1:min_hard_comp=0.25[a2];"
                    "[a1][a2]amix=inputs=2:duration=longest:dropout_transition=0,volume=2[aout]",
                    "-map", "0:v", "-map", "[aout]"]
        if fifos:
            cmd += ["-c:a", "libopus", "-b:a", "128k"] if p.fmt == "webm" else ["-c:a", "aac", "-b:a", "160k"]
        cmd.append(seg)
        return cmd

    def _start_segment(self) -> bool:
        p = self._params
        seg = os.path.join(self._tmp, f"seg{len(self._segments):03d}.mkv")
        self._log_path = os.path.join(self._tmp, f"ffmpeg{len(self._segments):03d}.log")
        from . import audio
        sources = [s for s in (p.mic, p.system) if s]
        self._backend = audio_backend(p.ffmpeg) if sources else ""
        if sources and not self._backend:
            self.error.emit("Audio capture is not possible: 'parec' is missing and this ffmpeg cannot read "
                            "PulseAudio. Recording without sound.")
            sources = []
        fifos = []
        if self._backend == "pulse":
            fifos = list(sources)               # ffmpeg opens the PulseAudio sources itself
        else:
            for i, _ in enumerate(sources):
                f = os.path.join(self._tmp, f"audio{i}.fifo")
                if os.path.exists(f):
                    os.remove(f)
                os.mkfifo(f)
                fifos.append(f)
        self._fifos = fifos if self._backend != "pulse" else []
        try:
            self._ff = subprocess.Popen(self._build_cmd(seg, fifos), stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, env=audio.env(),
                                        stderr=open(self._log_path, "wb"))
        except Exception as exc:
            self._cleanup_procs()
            self.error.emit(f"Could not start ffmpeg: {exc}")
            self._set_state("idle")
            return False
        # parec opens its FIFO only when ffmpeg has opened the read end, so audio and video
        # start together and no stale audio piles up in the pipe.
        self._parecs = []
        if self._backend in ("parec", "pasimple"):
            for src, fifo in zip(sources, fifos):
                if self._backend == "parec":
                    reader = 'exec parec --device="$1" --format=s16le --rate=48000 --channels=2 --latency-msec=30'
                else:
                    reader = 'exec "%s" -m screenbubble.pa_record "$1"' % sys.executable
                sh = ["sh", "-c", reader + ' > "$2"', "sh", src, fifo]
                self._parecs.append(subprocess.Popen(sh, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                     env=audio.env()))
        self._segments.append(seg)
        self._seg_t0 = time.monotonic()
        self._set_state("recording")
        self._watch.start()
        return True

    def _stop_segment(self):
        self._watch.stop()
        ff = self._ff
        if ff is not None:
            try:
                ff.stdin.write(b"q")
                ff.stdin.flush()
                ff.stdin.close()
            except Exception:
                pass
            try:
                ff.wait(timeout=12)
            except subprocess.TimeoutExpired:
                ff.terminate()
                try:
                    ff.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    ff.kill()
        self._cleanup_procs()

    def _cleanup_procs(self):
        for pr in self._parecs:
            try:
                pr.terminate()
                pr.wait(timeout=2)
            except Exception:
                try:
                    pr.kill()
                except Exception:
                    pass
        self._parecs = []
        for f in self._fifos:
            try:
                os.remove(f)
            except OSError:
                pass
        self._fifos = []
        self._ff = None

    def _log_tail(self, n: int = 12) -> str:
        try:
            with open(self._log_path, "r", errors="replace") as fh:
                return "".join(fh.readlines()[-n:]).strip()
        except OSError:
            return ""

    def _check_alive(self):
        if self._ff is not None and self._ff.poll() is not None and self.state == "recording":
            tail = self._log_tail()
            self._watch.stop()
            self._cleanup_procs()
            self._set_state("idle")
            self.error.emit("Recording stopped unexpectedly.\n\n" + (tail or "ffmpeg exited."))

    def _finalize(self):
        p = self._params
        segs = [s for s in self._segments if os.path.exists(s) and os.path.getsize(s) > 2048]
        if not segs:
            self._set_state_threadsafe("idle")
            self.error.emit("Nothing was recorded (the recording was too short).")
            return
        os.makedirs(os.path.dirname(p.out_path), exist_ok=True)
        try:
            lst = os.path.join(self._tmp, "list.txt")
            with open(lst, "w") as fh:
                for s in segs:
                    fh.write("file '{}'\n".format(s.replace("'", "'\\''")))
            acodec = ["-c:a", "libopus", "-b:a", "128k"] if p.fmt == "webm" else ["-c:a", "aac", "-b:a", "160k"]
            # Re-encoding only the (cheap) audio rebuilds clean timestamps from the sample count. Some ffmpeg
            # versions keep absolute wall-clock timestamps for audio, which produced files with a bogus
            # duration of hundreds of thousands of hours that players (GStreamer) refuse to open.
            cmd = [p.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                   "-safe", "0", "-i", lst, "-c:v", "copy",
                   "-af", "asetpts=PTS-STARTPTS,aresample=async=1:min_hard_comp=0.25"] + acodec
            if p.fmt == "mp4":
                cmd += ["-movflags", "+faststart"]
            cmd.append(p.out_path)
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0 or not os.path.exists(p.out_path):
                raise RuntimeError(res.stderr.strip() or "ffmpeg could not join the segments")
            shutil.rmtree(self._tmp, ignore_errors=True)
        except Exception as exc:
            self._set_state_threadsafe("idle")
            self.error.emit(f"Could not write the final file: {exc}\nRaw segments are kept in {self._tmp}")
            return
        self._set_state_threadsafe("idle")
        self.finished.emit(p.out_path)

    def _set_state_threadsafe(self, s: str):
        # Signals are queued to the GUI thread automatically; just update the attribute then emit.
        self.state = s
        self.stateChanged.emit(s)
