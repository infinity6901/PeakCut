"""A line of text (usually the account's handle) burned into the copy of a clip that is uploaded, chosen per
account or platform. The finished clip file is never touched: a copy is made when a post goes out and kept, so
posting the same clip to the same account again does not make it twice.

Settings are per user, in watermark_text.json:
  {"enabled": false, "text": "", "platforms": {"youtube": "", ...}, "accounts": {"<id>": "text" | "off"},
   "style": "low" | "center" | "drift", "size": "s" | "m" | "l", "opacity": 20..100}
Which text an account gets: its own, else its platform's, else its handle, else the default text."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import config, ctx, logs

log = logs.get("handlemark")
STYLES = ("low", "center", "drift")
SIZES = {"s": 38, "m": 48, "l": 60}          # pixels, in a 1080 wide frame
MAX_TEXT = 40
PLATFORMS = ("youtube", "instagram", "tiktok")
FONT = "Poppins-Bold.ttf"
DEFAULTS = {"enabled": False, "text": "", "platforms": {}, "accounts": {}, "style": "low", "size": "m", "opacity": 60}


def _file() -> Path:
    return config.user_dir(ctx.uid()) / "watermark_text.json"


def clean_text(v) -> str:
    return " ".join(str(v or "").replace("\x00", "").split())[:MAX_TEXT]


def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"enabled": bool(d.get("enabled")), "text": clean_text(d.get("text")),
            "platforms": {k: clean_text(v) for k, v in (d.get("platforms") or {}).items() if k in PLATFORMS and isinstance(v, str)},
            "accounts": {str(k)[:60]: ("off" if v == "off" else clean_text(v)) for k, v in (d.get("accounts") or {}).items() if isinstance(v, str)},
            "style": d.get("style") if d.get("style") in STYLES else "low",
            "size": d.get("size") if d.get("size") in SIZES else "m",
            "opacity": max(20, min(100, int(d["opacity"]) if isinstance(d.get("opacity"), (int, float)) else 60))}


def save(new: dict) -> dict:
    cur = load()
    for k in ("enabled", "text", "platforms", "accounts", "style", "size", "opacity"):
        if k in new:
            cur[k] = new[k]
    cur = {**cur, **{"accounts": {k: v for k, v in cur["accounts"].items() if v}, "platforms": {k: v for k, v in cur["platforms"].items() if v}}}
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur), encoding="utf-8")
    tmp.replace(f)
    return load()


def text_for(acc: dict, s: dict | None = None) -> str:
    """The text this account's posts carry, or "" for none."""
    s = s or load()
    if not s["enabled"]:
        return ""
    own = s["accounts"].get(acc.get("id", ""))
    if own == "off":
        return ""
    return own or s["platforms"].get(acc.get("platform", "")) or clean_text(acc.get("name")) or s["text"]


def _font() -> Path | None:
    for name in (FONT, "Poppins-ExtraBold.ttf"):
        f = config.FONTS_DIR / name
        if f.is_file():
            return f
    return next(iter(sorted(config.FONTS_DIR.glob("*.ttf"))), None)


def _position(style: str, size: int) -> tuple:
    if style == "center":
        return "(w-text_w)/2", "(h-text_h)/2"
    if style == "drift":
        return "(w-text_w)/2+sin(t/2.5)*90", "h*0.46+sin(t/3.1)*40"
    return "(w-text_w)/2", "h*0.77"


def path_for(master: Path, acc: dict) -> Path:
    """The file to upload for this account: a copy of the clip with the text on it, or the clip itself when there is
    no text to put or the copy could not be made (a post is never held up by the watermark)."""
    master = Path(master)
    try:
        s = load()
        text = text_for(acc, s)
        font = _font()
        if not text or not font or not master.is_file():
            return master
        key = hashlib.sha1(f"{text}|{s['style']}|{s['size']}|{s['opacity']}|{master.stat().st_mtime_ns}|{master.stat().st_size}".encode()).hexdigest()[:12]
        out_dir = master.parent / "wm"
        out = out_dir / f"{master.stem}-{key}.mp4"
        if out.is_file():
            return out
        out_dir.mkdir(exist_ok=True)
        for old in out_dir.glob(f"{master.stem}-*.mp4"):      # one copy per clip is kept: the newest
            old.unlink(missing_ok=True)
        _make(master, out, text, s, font)
        return out
    except Exception:  # noqa: BLE001
        log.warning("Watermark failed for %s: uploading the clip as it is", master.name, exc_info=True)
        return master


def _make(master: Path, out: Path, text: str, s: dict, font: Path):
    from . import render
    work = Path(tempfile.mkdtemp(prefix="wm"))
    try:
        shutil.copyfile(font, work / "f.ttf")             # short relative names: a drive letter breaks the filter syntax
        (work / "t.txt").write_text(text, encoding="utf-8")
        x, y = _position(s["style"], SIZES[s["size"]])
        vf = (f"drawtext=fontfile=f.ttf:textfile=t.txt:fontsize={SIZES[s['size']]}:fontcolor=white@{s['opacity'] / 100:.2f}:"
              f"borderw=2:bordercolor=black@{min(0.8, s['opacity'] / 100):.2f}:x='{x}':y='{y}'")
        last = ""
        for label, enc in render.encoders_to_try():
            p = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(master), "-vf", vf, "-map", "0:v:0", "-map", "0:a:0?",
                                "-c:a", "copy", "-movflags", "+faststart", "-pix_fmt", *enc, "out.mp4"], cwd=work,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=render.RENDER_SECONDS,
                               creationflags=render.NO_WINDOW)
            if p.returncode == 0:
                shutil.move(str(work / "out.mp4"), str(out))
                return
            last = p.stderr[-300:]
        raise RuntimeError(last or "ffmpeg failed")
    finally:
        shutil.rmtree(work, ignore_errors=True)
