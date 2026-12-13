"""Minimal 'parec' replacement using libpulse-simple through ctypes.

libpulse-simple.so.0 is installed on practically every desktop (it is a dependency of
many audio apps) even when the 'parec' tool itself is missing. Works with PulseAudio and
PipeWire (pipewire-pulse).

Usage:  python -m screenbubble.pa_record DEVICE > raw.s16le
Writes 48 kHz stereo signed 16-bit little-endian PCM to stdout until terminated.
DEVICE may be "@DEFAULT_SOURCE@", "@DEFAULT_MONITOR@" or a real source name.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys

PA_SAMPLE_S16LE = 3
PA_STREAM_RECORD = 2
RATE, CHANNELS = 48000, 2
CHUNK = RATE * CHANNELS * 2 // 50          # 20 ms


class _SampleSpec(ctypes.Structure):
    _fields_ = [("format", ctypes.c_int), ("rate", ctypes.c_uint32), ("channels", ctypes.c_uint8)]


class _BufferAttr(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("maxlength", "tlength", "prebuf", "minreq", "fragsize")]


def _load():
    for name in ("libpulse-simple.so.0", ctypes.util.find_library("pulse-simple") or ""):
        if name:
            try:
                return ctypes.CDLL(name)
            except OSError:
                continue
    return None


def available() -> bool:
    return _load() is not None


def main(argv: list[str]) -> int:
    lib = _load()
    if lib is None:
        sys.stderr.write("libpulse-simple not found\n")
        return 2
    device = argv[1] if len(argv) > 1 else "@DEFAULT_SOURCE@"
    dev = None if device in ("", "@DEFAULT_SOURCE@") else device.encode()

    lib.pa_simple_new.restype = ctypes.c_void_p
    lib.pa_simple_new.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
                                  ctypes.c_char_p, ctypes.POINTER(_SampleSpec), ctypes.c_void_p,
                                  ctypes.POINTER(_BufferAttr), ctypes.POINTER(ctypes.c_int)]
    lib.pa_simple_read.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_int)]
    lib.pa_simple_free.argtypes = [ctypes.c_void_p]
    lib.pa_strerror.restype = ctypes.c_char_p

    spec = _SampleSpec(PA_SAMPLE_S16LE, RATE, CHANNELS)
    attr = _BufferAttr(0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, CHUNK * 2)   # small fragments = low latency
    err = ctypes.c_int(0)
    stream = lib.pa_simple_new(None, b"ScreenBubble", PA_STREAM_RECORD, dev, b"recording",
                               ctypes.byref(spec), None, ctypes.byref(attr), ctypes.byref(err))
    if not stream:
        sys.stderr.write("pa_simple_new failed: %s\n" % lib.pa_strerror(err.value).decode(errors="replace"))
        return 3

    buf = ctypes.create_string_buffer(CHUNK)
    out = sys.stdout.buffer
    try:
        while True:
            if lib.pa_simple_read(stream, buf, CHUNK, ctypes.byref(err)) < 0:
                sys.stderr.write("pa_simple_read failed: %s\n" % lib.pa_strerror(err.value).decode(errors="replace"))
                return 4
            out.write(buf.raw)
            out.flush()
    except (BrokenPipeError, KeyboardInterrupt):
        return 0
    finally:
        lib.pa_simple_free(stream)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
