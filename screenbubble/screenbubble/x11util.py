"""Small X11 helpers (python-xlib): window list, geometry, raise, compositor check."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

try:
    from Xlib import X, display, protocol
except Exception:  # pragma: no cover - python-xlib missing
    X = display = protocol = None


@dataclass
class XWindow:
    wid: int
    title: str
    x: int
    y: int
    w: int
    h: int
    pid: int = 0

    @property
    def label(self) -> str:
        t = self.title if len(self.title) <= 60 else self.title[:57] + "..."
        return f"{t}  [{self.w}x{self.h}]"


def available() -> bool:
    return display is not None and bool(os.environ.get("DISPLAY"))


def compositor_running() -> bool:
    """True when a compositing manager owns _NET_WM_CM_Sn (needed for per-pixel transparency)."""
    if not available():
        return True
    try:
        d = display.Display()
        atom = d.intern_atom(f"_NET_WM_CM_S{d.get_default_screen()}")
        owner = d.get_selection_owner(atom)
        d.close()
        return owner != X.NONE
    except Exception:
        return True


def _prop(d, win, name, ptype=X.AnyPropertyType):
    try:
        p = win.get_full_property(d.intern_atom(name), ptype)
    except Exception:
        return None
    return None if p is None else p.value


def _title(d, win) -> str:
    v = _prop(d, win, "_NET_WM_NAME")
    if v:
        try:
            return bytes(v).decode("utf-8", "replace") if not isinstance(v, str) else v
        except Exception:
            pass
    try:
        n = win.get_wm_name()
        if isinstance(n, bytes):
            n = n.decode("latin-1", "replace")
        return n or ""
    except Exception:
        return ""


def _window_info(d, root, win) -> Optional[XWindow]:
    try:
        g = win.get_geometry()
        c = root.translate_coords(win, 0, 0)
    except Exception:
        return None
    x, y, w, h = c.x, c.y, g.width, g.height
    gtk = _prop(d, win, "_GTK_FRAME_EXTENTS")      # client-side decorations: invisible shadow margin
    net = _prop(d, win, "_NET_FRAME_EXTENTS")      # server-side decorations: title bar and borders
    if gtk is not None and len(gtk) == 4:
        l, r, t, b = (int(v) for v in gtk)
        x, y, w, h = x + l, y + t, w - l - r, h - t - b
    elif net is not None and len(net) == 4:
        l, r, t, b = (int(v) for v in net)
        x, y, w, h = x - l, y - t, w + l + r, h + t + b
    pid_v = _prop(d, win, "_NET_WM_PID")
    pid = int(pid_v[0]) if pid_v else 0
    return XWindow(win.id, _title(d, win), x, y, w, h, pid)


def list_windows(stacking: bool = False, exclude_pid: Optional[int] = None) -> list[XWindow]:
    """Visible top-level windows on the current workspace.

    stacking=True returns bottom-to-top order (so the last match under the pointer is on top).
    """
    if not available():
        return []
    result: list[XWindow] = []
    try:
        d = display.Display()
        root = d.screen().root
        key = "_NET_CLIENT_LIST_STACKING" if stacking else "_NET_CLIENT_LIST"
        ids = _prop(d, root, key) or _prop(d, root, "_NET_CLIENT_LIST") or []
        cur = _prop(d, root, "_NET_CURRENT_DESKTOP")
        cur = int(cur[0]) if cur else None
        hidden = d.intern_atom("_NET_WM_STATE_HIDDEN")
        skip_types = {d.intern_atom(n) for n in (
            "_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_SPLASH",
            "_NET_WM_WINDOW_TYPE_TOOLTIP", "_NET_WM_WINDOW_TYPE_NOTIFICATION", "_NET_WM_WINDOW_TYPE_DND",
            "_NET_WM_WINDOW_TYPE_DROPDOWN_MENU", "_NET_WM_WINDOW_TYPE_POPUP_MENU")}
        for wid in ids:
            win = d.create_resource_object("window", int(wid))
            state = _prop(d, win, "_NET_WM_STATE") or []
            if hidden in list(state):
                continue
            wtype = _prop(d, win, "_NET_WM_WINDOW_TYPE") or []
            if any(t in skip_types for t in wtype):
                continue
            desk = _prop(d, win, "_NET_WM_DESKTOP")
            if cur is not None and desk:
                dv = int(desk[0])
                if dv != 0xFFFFFFFF and dv != cur:
                    continue
            info = _window_info(d, root, win)
            if info is None or info.w < 40 or info.h < 40:
                continue
            if exclude_pid and info.pid == exclude_pid:
                continue
            if not info.title:
                continue
            result.append(info)
        d.close()
    except Exception:
        return result
    return result


def window_info(wid: int) -> Optional[XWindow]:
    if not available():
        return None
    try:
        d = display.Display()
        info = _window_info(d, d.screen().root, d.create_resource_object("window", wid))
        d.close()
        return info
    except Exception:
        return None


def raise_window(wid: int) -> None:
    """Ask the window manager to bring a window to the front (EWMH _NET_ACTIVE_WINDOW)."""
    if not available():
        return
    try:
        d = display.Display()
        root = d.screen().root
        win = d.create_resource_object("window", wid)
        ev = protocol.event.ClientMessage(
            window=win, client_type=d.intern_atom("_NET_ACTIVE_WINDOW"),
            data=(32, [1, X.CurrentTime, 0, 0, 0]))
        root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.flush()
        d.close()
    except Exception:
        pass
