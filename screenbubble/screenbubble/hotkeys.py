"""Global hotkeys (X11) through pynput. Degrades silently when pynput is unavailable."""
from __future__ import annotations

from PyQt5.QtCore import QObject, pyqtSignal

_MOD = {"ctrl": "<ctrl>", "control": "<ctrl>", "alt": "<alt>", "shift": "<shift>",
        "meta": "<cmd>", "super": "<cmd>"}
_SPECIAL = {"space": "<space>", "return": "<enter>", "enter": "<enter>", "esc": "<esc>",
            "tab": "<tab>", "backspace": "<backspace>", "pause": "<pause>", "print": "<print>",
            "home": "<home>", "end": "<end>", "ins": "<insert>", "del": "<delete>",
            "pgup": "<page_up>", "pgdown": "<page_down>", "up": "<up>", "down": "<down>",
            "left": "<left>", "right": "<right>"}


def qt_to_pynput(seq: str) -> str:
    """'Ctrl+Alt+R' -> '<ctrl>+<alt>+r'. Returns '' if the sequence is unusable."""
    parts = [p.strip() for p in seq.split("+") if p.strip()]
    if len(parts) < 2:
        return ""
    out = []
    for part in parts:
        low = part.lower()
        if low in _MOD:
            out.append(_MOD[low])
        elif low in _SPECIAL:
            out.append(_SPECIAL[low])
        elif len(low) >= 2 and low[0] == "f" and low[1:].isdigit():
            out.append(f"<{low}>")
        elif len(low) == 1:
            out.append(low)
        else:
            return ""
    return "+".join(out)


class HotkeyManager(QObject):
    triggered = pyqtSignal(str)       # action name

    def __init__(self, parent=None):
        super().__init__(parent)
        self._listener = None
        self.error = ""

    def set_bindings(self, bindings: dict[str, str]):
        """bindings: action -> Qt-style key sequence, e.g. {'toggle': 'Ctrl+Alt+R'}."""
        self.stop()
        try:
            from pynput import keyboard
        except Exception as exc:
            self.error = "Global hotkeys unavailable (pynput is not installed or has no X display)"
            return
        mapping = {}
        for action, seq in bindings.items():
            combo = qt_to_pynput(seq)
            if combo:
                mapping[combo] = (lambda a=action: self.triggered.emit(a))
        if not mapping:
            return
        try:
            self._listener = keyboard.GlobalHotKeys(mapping)
            self._listener.daemon = True
            self._listener.start()
            self.error = ""
        except Exception as exc:
            self.error = f"Global hotkeys unavailable ({exc})"
            self._listener = None

    def stop(self):
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
