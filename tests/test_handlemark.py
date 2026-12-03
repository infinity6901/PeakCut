"""Text on the posted copy of a clip: which text an account gets, a copy is made and kept, the clip file is never
changed, and a failure uploads the clip as it is. Real ffmpeg on a tiny video."""
import os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-hm-"), DATABASE_URL="", PEAKCUT_HW_ENCODE="0")
sys.path.insert(0, ".")
from studio import ctx, handlemark, render  # noqa: E402
ctx.set_uid("u_local")
render.install_fonts()
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

yt, ig = {"id": "yt_1", "platform": "youtube", "name": "My Channel"}, {"id": "ig_1", "platform": "instagram", "name": "@me"}
check("off by default: no text", handlemark.text_for(yt), "")
handlemark.save({"enabled": True, "text": "@default"})
check("an account with no text of its own shows its name", handlemark.text_for(ig), "@me")
check("...and with no name, the default", handlemark.text_for({"id": "x", "platform": "tiktok", "name": ""}), "@default")
handlemark.save({"platforms": {"youtube": "YT line"}})
check("a platform's text beats the name", handlemark.text_for(yt), "YT line")
handlemark.save({"accounts": {"yt_1": "Mine only"}})
check("an account's own text beats the platform's", handlemark.text_for(yt), "Mine only")
handlemark.save({"accounts": {"yt_1": "off"}})
check("'off' means none for that account", handlemark.text_for(yt), "")
check("text is trimmed to 40 characters on one line", handlemark.clean_text("a\n b " + "x" * 80), ("a b " + "x" * 80)[:40])
check("a bad style falls back", handlemark.load()["style"], "low")

d = Path(tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]))
master = d / "c1.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=2", "-f", "lavfi", "-i", "sine=f=300:d=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(master)], check=True)
before = master.read_bytes()
handlemark.save({"accounts": {"yt_1": "@brand"}, "style": "low", "size": "l", "opacity": 100})
out = handlemark.path_for(master, yt)
check("a copy is made, in its own folder", (out != master, out.parent.name, out.is_file()), (True, "wm", True))
check("the clip file is untouched", master.read_bytes() == before)
def bright(f):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(f), "-frames:v", "1", "-vf", "crop=900:200:90:1380,scale=90:20", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return float(np.frombuffer(raw, np.uint8).mean())
check("the text is drawn low in the frame (white on black)", bright(out) > bright(master) + 4, True)
has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
check("the sound is kept", has_audio, "audio")
mtime = out.stat().st_mtime_ns
check("the same post again reuses the copy", (handlemark.path_for(master, yt) == out, out.stat().st_mtime_ns == mtime), (True, True))
handlemark.save({"accounts": {"yt_1": "@other"}})
out2 = handlemark.path_for(master, yt)
check("changed text makes a new copy and drops the old one", (out2 != out, out2.is_file(), out.is_file()), (True, True, False))
handlemark.save({"enabled": False})
check("switched off: the clip itself", handlemark.path_for(master, yt), master)
handlemark.save({"enabled": True, "accounts": {"yt_1": "@x"}})
handlemark._make = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no ffmpeg"))
check("a failure uploads the clip as it is", handlemark.path_for(master, yt), master)
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
