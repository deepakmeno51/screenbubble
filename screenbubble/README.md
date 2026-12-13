<p align="center">
  <img src="docs/images/banner.png" alt="ScreenBubble - screen recorder for Linux with a draggable webcam bubble" width="100%">
</p>

<p align="center">
  <img alt="Platform: Linux (X11)" src="https://img.shields.io/badge/platform-Linux%20(X11)-1f6feb">
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="No root needed" src="https://img.shields.io/badge/install-no%20sudo%20needed-ff4d6d">
</p>

**ScreenBubble** is a screen recorder for Linux that puts your webcam on screen in a floating *bubble* you can **drag anywhere while you are recording**. Pick a shape (circle, hexagon, heart, star...), pick a border (neon, rainbow, gradient...), and record your screen, a single window, or any region, with microphone and computer sound.

It installs for your user only, with **no sudo and no system packages**, and shows up in your application menu like any other app.

## Why ScreenBubble

- **A webcam bubble you can move mid-recording.** Tutorials, demos, lectures and walkthroughs look better with a face on screen, and the right spot changes as the content changes. Just drag the bubble.
- **Make it yours.** 11 shapes and 8 border styles, your own colors, border width, size, drop shadow and mirroring.
- **Works on locked-down machines.** Everything installs under `~/.local`; it even brings its own ffmpeg if the system has none.
- **Simple to use.** Three tabs, one big record button, global hotkeys, a tray icon.

## Features

| | |
|---|---|
| **Capture** | Full screen (any monitor, or all screens together), a single window, or a free-drawn region |
| **Webcam bubble** | 11 shapes, 8 border styles, custom colors, resize with the mouse wheel, double-click to cycle shapes, snap to any corner |
| **Audio** | Microphone and/or computer sound (what you hear), mixed into one track. PulseAudio and PipeWire |
| **Controls** | Pause / resume, 0-10 s countdown, tray icon, global hotkeys, controls on the bubble's right-click menu |
| **Output** | MP4 (H.264 + AAC), WebM (VP9 + Opus) or MKV; 15 / 24 / 30 / 60 fps; three quality levels; optional mouse cursor |
| **Install** | One script, user-level, plus a clean uninstaller |

## Screenshots

<p align="center">
  <img src="docs/images/shapes.png" alt="The 11 bubble shapes with different borders" width="88%"><br>
  <sub>All 11 shapes. The webcam picture here is an illustrated placeholder.</sub>
</p>

<p align="center">
  <img src="docs/images/borders.png" alt="The 8 border styles" width="60%"><br>
  <sub>The 8 border styles: None, Solid, Dashed, Double, Gradient, Rainbow, Glow, Neon. Rainbow and Dashed animate while you record.</sub>
</p>

<table>
  <tr>
    <td align="center"><img src="docs/images/app-capture-window.png" alt="Capture tab" width="100%"><br><sub><b>Capture</b>: screen, window or region</sub></td>
    <td align="center"><img src="docs/images/app-webcam.png" alt="Webcam tab" width="100%"><br><sub><b>Webcam</b>: shape, border, size, position</sub></td>
    <td align="center"><img src="docs/images/app-audio.png" alt="Audio and output tab" width="100%"><br><sub><b>Audio &amp; Output</b>: sound, format, hotkeys</sub></td>
  </tr>
</table>

## Install

You need **Linux with an X11 session**, **Python 3.8+** and an internet connection for the first install. No root access is needed.

```bash
git clone https://github.com/deepakmeno51/screenbubble.git
cd screenbubble
bash install.sh
```

Downloaded the repository as a ZIP instead? Unzip it, open a terminal in the folder, and run `bash install.sh`.

Then start **ScreenBubble** from your application menu, or run it from a terminal:

```bash
screenbubble
```

If the terminal says `command not found`, add `~/.local/bin` to your PATH once:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

**Update:** pull the latest version (or download it again) and re-run `bash install.sh`. Your settings are kept.

**Uninstall:** `bash uninstall.sh` (add `--purge` to also delete settings and cache). Your recordings are never touched.

### What the installer does

- creates a private Python environment in `~/.local/share/screenbubble/venv` and installs the dependencies into it
- adds the launcher `~/.local/bin/screenbubble`
- adds a menu entry and icons under `~/.local/share/applications` and `~/.local/share/icons`
- reports which audio method and ffmpeg it found, and any system library Qt is missing

Nothing outside your home directory is modified.

### Run from source without installing

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m screenbubble
```

You can also `pip install .` (see `pyproject.toml`), which provides the `screenbubble` command.

## Using it

1. **Capture tab.** Choose **Full screen**, **Window** or **Region**. For a window, pick it from the list or press *Click a window...* and click it on screen. For a region, press *Select area...* and drag a rectangle.
2. **Webcam tab.** Tick *Show webcam bubble*, pick your camera, then shape, border, colors and size. The bubble on your desktop is the live preview.
3. **Audio & Output tab.** Tick *Microphone* and/or *Computer sound*, choose the folder, format and quality.
4. Press **Start recording**. The window hides and, after the countdown, recording starts. Press the hotkey, use the tray icon, or right-click the bubble to stop.

Videos are saved to `~/Videos/ScreenBubble` by default, named like `ScreenBubble_2026-12-13_11-30-00.mp4`.

### The bubble

| Do this | To get this |
|---|---|
| **Drag** | Move it anywhere, also while recording |
| **Mouse wheel** | Make it bigger or smaller |
| **Double-click** | Switch to the next shape |
| **Right-click** | Shape, border, size, snap to a corner, mirror, shadow, hide, and Start / Pause / Stop |

### Hotkeys

They work while the window is hidden and can be changed on the *Audio & Output* tab.

| Default | Action |
|---|---|
| `Ctrl+Alt+R` | Start / stop recording |
| `Ctrl+Alt+P` | Pause / resume |
| `Ctrl+Alt+B` | Show / hide the webcam bubble |

### Which format should I choose?

| Format | Codecs | Pick it when |
|---|---|---|
| **mp4** | H.264 + AAC | You want the most compatible file (default) |
| **webm** | VP9 + Opus | You want to upload to the web, or your player lacks H.264. Uses more CPU while recording |
| **mkv** | H.264 + AAC | You prefer Matroska |

### Tips for smooth recordings

- On a slower laptop, use **24 fps** and **Low** or **Medium** quality. Full-HD H.264 at 30 fps is easy for most modern machines; WebM/VP9 needs more CPU.
- In **Window** and **Region** mode, keep the bubble inside the captured area. By default ScreenBubble moves it there for you when recording starts.
- Use the right-click menu on the bubble to pause without bringing the main window back.

## How it works

- **Screen capture:** `ffmpeg` with the `x11grab` input, encoded in real time (libx264 or libvpx-vp9). A system ffmpeg is used if it can do that; otherwise the one bundled with `imageio-ffmpeg`.
- **The bubble is a normal always-on-top window**, so it is part of what gets captured. That is what makes it freely movable at any moment, with no compositing step.
- **Webcam:** OpenCV reads the camera (MJPG at 720p where available) in its own thread. Shapes and borders are painted with Qt's `QPainter`.
- **Audio:** raw sound is read with `parec`, or with a small built-in libpulse reader if `parec` is missing, or by ffmpeg's own PulseAudio input as a last resort. Microphone and system sound are mixed by ffmpeg.
- **Pause / resume:** each pause ends a segment and each resume starts a new one; stopping joins the segments. The video is copied, not re-encoded; only the audio is rebuilt so its timestamps are always clean.
- **Window mode:** window geometry comes from the window manager (EWMH properties through `python-xlib`), including client-side decorations.

## Requirements

| Needed | Notes |
|---|---|
| Linux, **X11** session | Wayland is not supported by the capture backend, see below |
| Python 3.8+ with `venv` | If `python3-venv` is missing, the installer bootstraps pip itself |
| A sound server (optional) | PulseAudio or PipeWire (`pipewire-pulse`) for audio |
| A webcam (optional) | Any V4L2 camera, `/dev/video*` |

Python packages (installed automatically): PyQt5, opencv-python-headless, numpy, python-xlib, pynput, imageio-ffmpeg.

Qt's X11 plugin needs a few common system libraries (`libxcb-*`, `libxkbcommon-x11`). Most desktops have them. If one is missing, the installer prints the exact names to ask an administrator for.

## Troubleshooting

| Problem | What to do |
|---|---|
| **Black recording / nothing captured** | You are most likely in a **Wayland** session. Log out and choose *Xorg* / *X11* on the login screen (`echo $XDG_SESSION_TYPE` should print `x11`) |
| `Could not load the Qt platform plugin "xcb"` | A system library is missing. The installer lists which; ask an administrator to install them (on Debian/Ubuntu: `libxcb-xinerama0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxkbcommon-x11-0`) |
| **No webcam found** | Check `ls /dev/video*`. Your user may need to be in the `video` group. Close other apps using the camera |
| **No audio devices / silent recording** | You need PulseAudio or PipeWire running. Choose *Default microphone* / *Default computer sound* and press *Refresh devices* |
| **Choppy audio** | Make sure you run 1.0.5 or newer. Also try one audio source at a time, and lower the frame rate or quality if the CPU is maxed out |
| Video won't play / shows a huge duration | Fixed in 1.0.4. Repair an old file: `ffmpeg -i old.mp4 -c:v copy -af asetpts=PTS-STARTPTS -c:a aac fixed.mp4` |
| **Hotkeys do nothing** | They need X11 and `pynput`. Another application may already use the combination: change it on the *Audio & Output* tab |
| Recording fails to start | The dialog shows the last lines of ffmpeg's output. Logs of the last recording are kept in `~/.cache/screenbubble/` when saving fails |
| `screenbubble: command not found` | Add `~/.local/bin` to your PATH (see Install), or use the menu entry |
| The menu entry does not appear | Log out and back in, or run `update-desktop-database ~/.local/share/applications` |

## Known limitations

- **X11 only.** Wayland needs a different capture path (the desktop portal and PipeWire); see the roadmap.
- **Window mode records the area a window covers when recording starts.** It does not follow the window if you move it.
- Without a compositing window manager, the bubble uses a hard-edged shape mask, so soft shadows and glow are clipped. Every mainstream desktop composites by default.
- Hardware video encoding (VAAPI / NVENC) is not used yet; encoding runs on the CPU.

## Roadmap

- [ ] Wayland support through the XDG desktop portal and PipeWire
- [ ] Window mode that follows the window
- [ ] Hardware encoders (VAAPI, NVENC)
- [ ] AppImage / Flatpak packaging
- [ ] Optional separate webcam track and click / keystroke highlights
- [ ] Custom bubble image masks

Ideas and pull requests are welcome.

## Project layout

```
install.sh, uninstall.sh      user-level installer and uninstaller
pyproject.toml                packaging metadata (pip install .)
requirements.txt              runtime dependencies
screenbubble/
  app.py                      main window, tray, settings
  overlay.py                  the draggable webcam bubble window
  shapes.py                   shape paths and border drawing
  camera.py                   V4L2 webcam thread (OpenCV)
  capture.py                  screens, region / window picker, countdown
  recorder.py                 ffmpeg x11grab engine, pause via segments, final join
  audio.py                    PulseAudio / PipeWire source discovery
  pa_record.py                small parec replacement (libpulse-simple via ctypes)
  x11util.py                  window list, geometry, raise, compositor check
  hotkeys.py                  global hotkeys (pynput)
tools/make_docs_images.py     regenerates docs/images from the real UI code
docs/images/                  screenshots used in this README
```

Settings are stored by Qt in `~/.config/ScreenBubble/ScreenBubble.conf`; temporary recording segments live in `~/.cache/screenbubble/` and are removed when a recording is saved.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m screenbubble                    # run the app
xvfb-run -a python tools/make_docs_images.py   # refresh the README images
```

The recorder can be exercised without hardware under a virtual display (`Xvfb`) with a stand-in `parec` script on `PATH`, which is how the audio and timestamp handling was tested.

## Status

ScreenBubble is an early release (1.0.x). It was developed and tested against virtual X displays and simulated audio sources, and by real use on a Linux laptop. Reports from other distributions, desktops and cameras are very welcome, please open an issue and include your distro, desktop, `echo $XDG_SESSION_TYPE`, and the error text.

## License

[MIT](LICENSE). Use it, change it, share it.
