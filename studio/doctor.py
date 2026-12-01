"""A check of this computer: is what PeakCut needs there? `python -m studio.doctor` prints it, and the dashboard shows
the same list. Nothing here makes a paid or network call. Each check says what it found and, when something is
missing, what to do about it.

Levels: ok (fine), warn (PeakCut runs, but something is missing or slower than it could be), fail (it cannot do its job)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import ai, config, fetch_model, media

OK, WARN, FAIL = "ok", "warn", "fail"


def _check(level: str, name: str, detail: str = "", fix: str = "") -> dict:
    return {"level": level, "name": name, "detail": detail, "fix": fix}


def _version(cmd: list) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=15, creationflags=media.NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return (out.splitlines() or [""])[0].strip()


def python_check() -> dict:
    v = sys.version_info
    s = f"{v.major}.{v.minor}.{v.micro}"
    if v < (3, 10):
        return _check(FAIL, "Python", s, "PeakCut needs Python 3.10 or newer. 3.12 is the safest.")
    if v >= (3, 14):
        return _check(WARN, "Python", s, "Some packages have no ready-made build for Python this new yet, and the install can fail. "
                                          "Python 3.12 is the safest (run-windows.bat sets up its own).")
    return _check(OK, "Python", s)


def ffmpeg_check() -> dict:
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        return _check(FAIL, "ffmpeg", "not found: " + ", ".join(missing),
                      "Windows: winget install Gyan.FFmpeg, then open a new terminal. Mac: brew install ffmpeg. Linux: your package manager.")
    return _check(OK, "ffmpeg", _version(["ffmpeg", "-version"]).replace("ffmpeg version ", "")[:60])


def encoder_check() -> dict:
    from . import render
    if os.environ.get("PEAKCUT_HW_ENCODE", "1").strip().lower() in ("0", "false", "no", "off"):
        return _check(WARN, "Video card encoding", "switched off (PEAKCUT_HW_ENCODE=0)", "Remove that setting to use a video card when there is one.")
    try:
        found = [label for label, _enc in render.encoders_to_try() if label != "x264"]
    except Exception:  # noqa: BLE001 - a broken ffmpeg is reported by its own check
        found = []
    if found:
        return _check(OK, "Video card encoding", "this ffmpeg can use " + ", ".join(found) + " (used when the card works)")
    return _check(WARN, "Video card encoding", "this ffmpeg has no card encoder, so the processor makes every clip",
                  "With an NVIDIA card, get an ffmpeg build with NVENC (the Gyan.FFmpeg one has it) and keep it first on PATH.")


def ytdlp_check() -> dict:
    try:
        import yt_dlp
        return _check(OK, "yt-dlp", yt_dlp.version.__version__)
    except ImportError:
        return _check(FAIL, "yt-dlp", "not installed", "pip install -r requirements.txt")


def js_check() -> dict:
    rt = media.js_runtimes()
    if rt:
        return _check(OK, "JavaScript runtime", ", ".join(rt) if isinstance(rt, (list, tuple, dict)) else str(rt))
    return _check(WARN, "JavaScript runtime", "none found: YouTube may refuse the best formats or stall on part downloads",
                  media.JS_HELP.strip())


def ai_check() -> dict:
    if ai.ready():
        return _check(OK, "AI", f"{ai.label()} with {', '.join(ai.models()[:2])}")
    return _check(FAIL, "AI", "no working AI set up, so no clips can be made",
                  "Open the AI page, pick a service, paste your key and choose a model.")


def speech_check() -> dict:
    try:
        have = fetch_model.ready()
    except Exception:  # noqa: BLE001
        have = False
    if have:
        return _check(OK, "Speech to text", "the speech model is on this computer")
    return _check(WARN, "Speech to text", "the speech model is not downloaded yet",
                  "It downloads by itself on the first video (about 650 MB). Keep the computer online until it finishes.")


def data_check() -> dict:
    d = Path(config.DATA_DIR)
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".doctor"
        probe.write_text("x")
        probe.unlink()
    except OSError as e:
        return _check(FAIL, "Data folder", f"{d} is not writable ({e.__class__.__name__})", "Pick a folder you can write to with PEAKCUT_DATA.")
    free = shutil.disk_usage(d).free / 1e9
    if free < 2:
        return _check(FAIL, "Disk space", f"{free:.1f} GB free where PeakCut keeps its data", "Free some space, or move the data with PEAKCUT_DATA.")
    if free < 10:
        return _check(WARN, "Disk space", f"{free:.1f} GB free", "Videos and clips add up quickly. Keep 10 GB or more free.")
    return _check(OK, "Data folder", f"{d}, {free:.0f} GB free")


def face_check() -> dict:
    try:
        import cv2  # noqa: F401
    except ImportError:
        return _check(WARN, "Webcam finder", "OpenCV is not installed, so the webcam is found by the AI only",
                      "pip install opencv-python-headless")
    return _check(OK, "Webcam finder", "OpenCV is installed")


CHECKS = (python_check, ffmpeg_check, encoder_check, ytdlp_check, js_check, ai_check, speech_check, data_check, face_check)


def run() -> list:
    out = []
    for fn in CHECKS:
        try:
            out.append(fn())
        except Exception as e:  # noqa: BLE001 - one broken check must not hide the others
            out.append(_check(WARN, fn.__name__.replace("_check", ""), f"could not be checked ({e.__class__.__name__})"))
    return out


def summary(rows: list | None = None) -> dict:
    rows = rows if rows is not None else run()
    return {"checks": rows, "fail": sum(r["level"] == FAIL for r in rows), "warn": sum(r["level"] == WARN for r in rows)}


def main() -> int:
    rows = run()
    mark = {OK: "OK  ", WARN: "WARN", FAIL: "FAIL"}
    for r in rows:
        print(f"{mark[r['level']]}  {r['name']}" + (f": {r['detail']}" if r["detail"] else ""))
        if r["fix"] and r["level"] != OK:
            print(f"      -> {r['fix']}")
    bad = sum(r["level"] == FAIL for r in rows)
    print("\n" + ("Something PeakCut needs is missing. Fix the FAIL lines above." if bad else "PeakCut has what it needs."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
