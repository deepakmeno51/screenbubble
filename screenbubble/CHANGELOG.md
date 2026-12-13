# Changelog

## 1.0.6
- Checkbox ticks are now visible, more breathing room in forms, hotkey hint hidden when empty.
- Added documentation images, a README with usage and troubleshooting, MIT license and `pyproject.toml`.

## 1.0.5
- Fixed choppy / crackling audio: audio is no longer stretched or squeezed to follow the clock. Only real gaps longer than 250 ms are filled.

## 1.0.4
- Fixed recordings that players (GStreamer) refused to open: newer ffmpeg versions kept absolute wall-clock timestamps for audio, giving a bogus duration of hundreds of thousands of hours. Streams now start at zero and the final file rebuilds the audio timeline.

## 1.0.3
- Added WebM (VP9 + Opus) output.
- Fixed duplicate audio timestamps after pause / resume in WebM.

## 1.0.2
- Audio capture no longer needs `parec`: built-in libpulse reader (`pa_record.py`) as a second option.
- Installer reports which audio method was found.

## 1.0.1
- Default microphone / default computer sound are always listed, even if device listing fails.
- Audio device discovery no longer depends on the system language or the PATH of menu launchers.
- ffmpeg's own PulseAudio input as a fallback.

## 1.0.0
- First release: screen / window / region capture, shaped and bordered webcam bubble movable during recording, microphone and system audio, pause / resume, countdown, global hotkeys, tray icon, user-level installer.
