import os
import sys


def main() -> int:
    # Capture coordinates must equal real screen pixels, so Qt's automatic HiDPI scaling stays off.
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication, QMessageBox

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, False)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, False)
    app = QApplication(sys.argv)
    from . import APP_ID, APP_NAME
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)

    from .app import STYLE, MainWindow
    app.setStyleSheet(STYLE)

    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" and not os.environ.get("SCREENBUBBLE_IGNORE_WAYLAND"):
        QMessageBox.warning(
            None, APP_NAME,
            "You are running a Wayland session. ScreenBubble records through X11, so only X11 / XWayland "
            "content can be captured and the recording may be black.\n\n"
            "Log out and choose 'Ubuntu on Xorg' / 'X11' on the login screen for full support.")

    win = MainWindow()
    win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
