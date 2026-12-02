"""Sound events: laughter, screaming, cheering, gasps and bangs heard in a video's audio, so the AI scout is told where
the crowd or the streamer reacted, not only where it got loud. Uses a small audio-tagging model (CED tiny, about 28 MB,
trained on AudioSet) through sherpa-onnx, which PeakCut already uses for speech. It is optional: once an admin downloads
it (Settings > Speech models) videos use it by themselves; without it nothing changes.

per_second() works out, for each second, how sure the model is of each kind of sound (0 to 1). label_for() turns a
stretch of seconds into one short label such as "laughter", or "" when nothing stood out."""
from __future__ import annotations

import csv
import hashlib
import shutil
import tarfile
import threading
import urllib.request

import numpy as np

from . import config, safe

NAME = "sherpa-onnx-ced-tiny-audio-tagging-2024-04-19"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/audio-tagging-models/" + NAME + ".tar.bz2"
SHA256 = "84baf315b57d61aa69480c4fee878dab54cbc7be3e877db334e65d8b087e23c3"
SIZE_MB = 28
CREDIT = "CED tiny audio tagging, trained on AudioSet (Apache-2.0)"

GROUPS = {
    "laughter": {"Laughter", "Belly laugh", "Baby laughter", "Giggle", "Snicker", "Chuckle, chortle"},
    "screaming": {"Screaming", "Shout", "Yell", "Children shouting"},
    "cheering": {"Cheering", "Applause"},
    "gasp": {"Gasp"},
    "bang": {"Explosion", "Gunshot, gunfire", "Boom"},
}
WINDOW, HOP = 3, 2              # seconds heard at once, and how far it moves each time
THRESHOLD = 0.35
TOP_K = 40
_lock = threading.Lock()        # the tagger is not shared between threads
_tagger = None
state = {"doing": False, "percent": 0, "error": ""}
_dl = threading.Lock()


def folder():
    return config.MODELS_DIR / NAME


def ready() -> bool:
    return (folder() / "model.int8.onnx").is_file() and (folder() / "class_labels_indices.csv").is_file()


def status() -> str:
    return "ready" if ready() else "downloading" if state["doing"] else "missing"


def _fetch() -> None:
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tmp, part = config.MODELS_DIR / "sound-model.tar.bz2", config.MODELS_DIR / "sound-model.unpacking"
    state.update(doing=True, percent=0, error="")
    try:
        digest = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=60) as r, open(tmp, "wb") as f:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                if total:
                    state["percent"] = min(99, got * 100 // total)
        if digest.hexdigest() != SHA256:
            raise ValueError("the downloaded file is not the one PeakCut expects, so it was not used")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir()
        with tarfile.open(tmp, "r:bz2") as t:
            for m in t.getmembers():
                if (m.isfile() or m.isdir()) and not m.name.startswith(("/", "..")) and ".." not in m.name.split("/"):
                    t.extract(m, part)
        if not (part / NAME / "model.int8.onnx").is_file():
            raise OSError("the download did not contain the model")
        shutil.rmtree(folder(), ignore_errors=True)
        (part / NAME).rename(folder())
        state["percent"] = 100
    except Exception as e:  # noqa: BLE001
        state["error"] = safe.friendly(e, 200)
    finally:
        tmp.unlink(missing_ok=True)
        shutil.rmtree(part, ignore_errors=True)
        state["doing"] = False


def start() -> None:
    """Download the model in the background (one download at a time)."""
    if ready() or state["doing"]:
        return
    threading.Thread(target=lambda: _dl.acquire(False) and (_fetch(), _dl.release()), daemon=True).start()


def remove() -> None:
    global _tagger
    if state["doing"]:
        raise RuntimeError("The sound model is still downloading.")
    with _lock:
        _tagger = None
        shutil.rmtree(folder(), ignore_errors=True)


def _load():
    global _tagger
    if _tagger is None:
        import sherpa_onnx as s
        d = folder()
        cfg = s.AudioTaggingConfig(model=s.AudioTaggingModelConfig(ced=str(d / "model.int8.onnx"), num_threads=2),
                                   labels=str(d / "class_labels_indices.csv"), top_k=TOP_K)
        _tagger = s.AudioTagging(cfg)
    return _tagger


def _score(chunk: np.ndarray, tagger=None) -> dict:
    """{kind: 0..1} for one stretch of 16 kHz audio (int16)."""
    t = tagger or _load()
    st = t.create_stream()
    st.accept_waveform(16000, chunk.astype(np.float32) / 32768.0)
    got = {}
    for ev in t.compute(st):
        for kind, names in GROUPS.items():
            if ev.name in names:
                got[kind] = max(got.get(kind, 0.0), float(ev.prob))
    return got


def per_second(audio: np.ndarray, tagger=None, progress=None) -> dict:
    """{kind: float32 array with one value per second}. Silent stretches are skipped (they hold nothing to hear).
    Returns {} when the model is not there or anything goes wrong: this is a bonus, never a reason to fail a video."""
    try:
        if tagger is None and not ready():
            return {}
        n = len(audio) // 16000
        if n < WINDOW:
            return {}
        out = {k: np.zeros(n, dtype=np.float32) for k in GROUPS}
        with _lock:
            for t0 in range(0, n - WINDOW + 1, HOP):
                chunk = audio[t0 * 16000:(t0 + WINDOW) * 16000]
                if int(np.abs(chunk).max()) < 300:
                    continue
                for kind, p in _score(chunk, tagger).items():
                    out[kind][t0:t0 + WINDOW] = np.maximum(out[kind][t0:t0 + WINDOW], p)
                if progress and t0 % 600 == 0:
                    progress(t0 / n)
        return out
    except Exception:  # noqa: BLE001
        return {}


def label_for(ev: dict, s: float, e: float, offset: float = 0.0) -> str:
    """The strongest kind of sound between s and e seconds (plus offset), or "" when none passes the threshold."""
    best, name = THRESHOLD, ""
    for kind, arr in (ev or {}).items():
        a, b = int(max(0, s + offset)), int(max(0, e + offset)) + 1
        seg = arr[a:b]
        if len(seg) and float(seg.max()) >= best:
            best, name = float(seg.max()), kind
    return name


REACT = ("laughter", "cheering", "screaming")      # reactions that should be allowed to finish before the clip ends
MAX_EXTRA = 4.0                                   # the most a clip is ever lengthened for one
PAD = 0.4                                         # a little room after the reaction fades


def snap_end(ev: dict, end: float, offset: float = 0.0, limit: float = None) -> float:
    """If a clip would be cut while a laugh, cheer or scream is still going, the end moves to just after it fades:
    never more than MAX_EXTRA seconds later, and never past `limit` (the longest a clip may be). Clips that end in
    quiet are returned as they are."""
    if not ev:
        return end
    n = min(len(ev[k]) for k in REACT if k in ev) if any(k in ev for k in REACT) else 0
    if not n:
        return end
    hot = lambda i: 0 <= i < n and any(float(ev[k][i]) >= THRESHOLD for k in REACT if k in ev)   # noqa: E731
    i = int(end + offset)
    if not hot(i):
        return end
    j = i
    while hot(j) and j - i < MAX_EXTRA:
        j += 1
    new = j - offset + PAD
    new = max(end, min(new, end + MAX_EXTRA))
    return round(min(new, limit) if limit is not None else new, 2)
