"""PulseAudio / PipeWire source discovery through pactl."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

DEFAULT_MIC = "@DEFAULT_SOURCE@"
DEFAULT_SYSTEM = "@DEFAULT_MONITOR@"

_EXTRA_PATHS = ["/usr/bin", "/usr/local/bin", "/bin", "/usr/sbin", "/run/current-system/sw/bin",
                os.path.expanduser("~/.local/bin"), "/snap/bin"]


@dataclass
class AudioSource:
    name: str
    description: str
    monitor: bool       # True = "what you hear" (a sink monitor), False = a microphone/line-in


def env() -> dict:
    """Environment for pactl/parec: English output (we parse it) and a PATH that works from menu launchers."""
    e = dict(os.environ)
    e["LC_ALL"] = "C"
    e["LANG"] = "C"
    e.pop("LANGUAGE", None)
    parts = [p for p in e.get("PATH", "").split(":") if p]
    for p in _EXTRA_PATHS:
        if p not in parts:
            parts.append(p)
    e["PATH"] = ":".join(parts)
    return e


def _which(name: str):
    return shutil.which(name, path=env()["PATH"])


def have_parec() -> bool:
    return _which("parec") is not None


def have_pactl() -> bool:
    return _which("pactl") is not None


def _run(*args: str) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=10, env=env()).stdout
    except Exception:
        return ""


def list_sources() -> list[AudioSource]:
    if not have_pactl():
        return []
    out = _run("pactl", "list", "sources")
    sources: list[AudioSource] = []
    name = desc = None
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            if name:
                sources.append(AudioSource(name, desc or name, name.endswith(".monitor")))
            name, desc = s.split(":", 1)[1].strip(), None
        elif s.startswith("Description:"):
            desc = s.split(":", 1)[1].strip()
    if name:
        sources.append(AudioSource(name, desc or name, name.endswith(".monitor")))
    if sources:
        return sources
    # Fallback: the short listing is "index<TAB>name<TAB>module<TAB>format<TAB>state"
    for line in _run("pactl", "list", "short", "sources").splitlines():
        cols = line.split("\t")
        if len(cols) >= 2 and cols[1].strip():
            n = cols[1].strip()
            sources.append(AudioSource(n, n, n.endswith(".monitor")))
    return sources


def default_source() -> str:
    return _run("pactl", "get-default-source").strip()


def default_sink_monitor() -> str:
    sink = _run("pactl", "get-default-sink").strip()
    return f"{sink}.monitor" if sink else ""


def diagnose() -> str:
    """One-line explanation shown in the UI when something is missing."""
    if not audio_possible(_ffmpeg_for_diag()):
        return ("No way to capture audio was found (no 'parec', no libpulse, and your ffmpeg has no PulseAudio "
                "input). Ask an admin to install 'pulseaudio-utils' and 'libpulse0'.")
    if not have_pactl():
        return "'pactl' was not found, so devices cannot be listed. The default devices can still be used."
    return ""


def audio_possible(ffmpeg: str = "") -> bool:
    """True if some backend can capture audio (parec, libpulse-simple helper, or ffmpeg's pulse input)."""
    if have_parec():
        return True
    from . import pa_record
    if pa_record.available():
        return True
    if ffmpeg:
        from .recorder import ffmpeg_has_pulse
        return ffmpeg_has_pulse(ffmpeg)
    return False


def _ffmpeg_for_diag() -> str:
    from .recorder import find_ffmpeg
    return find_ffmpeg() or ""
