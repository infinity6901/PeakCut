"""A push-in on the loudest moment: the moment is found from the sound, the clip is made with it, and only the
stretch around that moment looks different from a plain clip. Real ffmpeg on a tiny video."""
import os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-punch-"), DATABASE_URL="", PEAKCUT_HW_ENCODE="0")
sys.path.insert(0, ".")
from studio import render  # noqa: E402
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)
def ff(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)

tmp = Path(os.environ["PEAKCUT_DATA"])
# 8 seconds: a quiet hum, with a loud burst from 4.0 to 4.5
ff("-f", "lavfi", "-i", "sine=f=220:d=8", "-f", "lavfi", "-i", "sine=f=880:d=0.5", "-filter_complex",
   "[0:a]volume=0.02[a];[1:a]adelay=4000,volume=0.9[b];[a][b]amix=inputs=2:duration=first:normalize=0", str(tmp / "a.wav"))
ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=8", "-i", str(tmp / "a.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(tmp / "src.mp4"))
t = render.peak_second(tmp / "src.mp4", 0, 8)
check("the loudest moment is found", t is not None and 3.75 <= t <= 4.5, True)
ff("-f", "lavfi", "-i", "anullsrc=d=8", str(tmp / "q.wav"))
ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=8", "-i", str(tmp / "q.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(tmp / "quiet.mp4"))
check("silence has none", render.peak_second(tmp / "quiet.mp4", 0, 8), None)
check("the filter has no stray quotes or missing commas", render._punch(2.0).startswith("scale=w='trunc(") and render._punch(2.0).endswith(f"crop={render.W}:{render.H}"))

def make(name, punch):
    clip = {"start": 0, "end": 8, "hook": "", "style": "bounce", "layout": "blur", "captions": False, "punch": punch}
    r = render.render_clip(tmp / "src.mp4", tmp / "out", name, clip, [], 640, 360, extras={})
    return tmp / "out" / r["file"]
def frame(f, at):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(f), "-frames:v", "1", "-vf", "scale=108:192", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).astype(float)
plain, zoomed = make("plain", False), make("zoom", True)
d_at = np.abs(frame(plain, 4.5) - frame(zoomed, 4.5)).mean()
d_before = np.abs(frame(plain, 1.0) - frame(zoomed, 1.0)).mean()
check("away from the moment the two clips match", d_before < 3, True)
check("at the moment the zoomed one differs", d_at > d_before + 5, True)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(zoomed)], capture_output=True, text=True).stdout)
check("the length is unchanged", round(dur), 8)
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
