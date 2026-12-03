"""The chat of a past YouTube stream (its "live chat replay"), used the way live chat is: moments where it got much
busier, and a mood for a heading. Past videos had no chat signal before; only live recordings did.

yt-dlp downloads the replay as a "live_chat" subtitle file (one JSON object per line). Only counts are kept from
it: when each message came, who sent it (to tell a crowd from one person), and its mood. The text is thrown away.
Everything is best effort: a video with no chat replay simply has no chat signal."""
from __future__ import annotations

import collections
import json
import logging
from pathlib import Path

import numpy as np

from . import chatmood, logs, media

log = logs.get("replaychat")
WINDOW = 6          # seconds after a moment that its reactions may come in, as for live chat
MIN_SECONDS = 60    # too short a video says nothing about what is usual


def _text(runs) -> str:
    out = []
    for r in runs or []:
        if not isinstance(r, dict):
            continue
        if "text" in r:
            out.append(str(r["text"]))
        elif isinstance(r.get("emoji"), dict):
            e = r["emoji"]
            out.append(str(e.get("emojiId") or ((e.get("shortcuts") or [""])[0])))
    return " ".join(out)


def _messages(obj):
    """Every text message under this parsed line: (seconds into the video, author id, mood)."""
    found = []

    def walk(o, offset):
        if isinstance(o, dict):
            if "videoOffsetTimeMsec" in o:
                try:
                    offset = float(o["videoOffsetTimeMsec"]) / 1000
                except (TypeError, ValueError):
                    pass
            m = o.get("liveChatTextMessageRenderer")
            if isinstance(m, dict) and offset is not None:
                found.append((offset, str(m.get("authorExternalChannelId") or ""), chatmood.mood(_text((m.get("message") or {}).get("runs")))))
            for v in o.values():
                walk(v, offset)
        elif isinstance(o, list):
            for v in o:
                walk(v, offset)

    walk(obj, None)
    return found


def parse(path: Path) -> list:
    """The messages of a downloaded replay file, in time order. Lines that cannot be read are skipped."""
    out = []
    try:
        with Path(path).open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    out += _messages(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        return []
    return sorted(m for m in out if m[0] >= 0)


def fetch(url: str, folder: Path) -> list:
    """The chat replay of a YouTube video, or [] when it has none (not a stream, chat off, or the download failed)."""
    if not media.is_youtube(url):
        return []
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("replaychat.*"):
        old.unlink(missing_ok=True)
    try:
        with media._ydl({"skip_download": True, "writesubtitles": True, "subtitleslangs": ["live_chat"],
                         "outtmpl": str(folder / "replaychat.%(ext)s"), "extract_flat": False}) as y:
            y.download([url])
    except Exception as e:  # noqa: BLE001 - no replay is normal, not a failure of the video
        log.info("No chat replay for %s: %s", url, str(e)[:200])
    files = sorted(folder.glob("replaychat*.json*"))
    msgs = parse(files[0]) if files else []
    for f in files:
        f.unlink(missing_ok=True)
    log.info("Chat replay: %d messages", len(msgs))
    return msgs


class Chat:
    """Per-second counts of a replay: `spike(s, e)` as the AI step wants it, and `hook(s, e)` for a heading."""

    def __init__(self, msgs: list, duration: float):
        n = int(duration) + WINDOW + 2
        self.msgs = len(msgs)
        self.count = np.zeros(n)
        self.people = [set() for _ in range(n)]
        self.moods = collections.defaultdict(collections.Counter)
        for t, who, m in msgs:
            i = int(t)
            if i >= n:
                continue
            self.count[i] += 1
            if who:
                self.people[i].add(who)
            if m:
                self.moods[i][m] += 1
        self.duration = duration

    def usable(self) -> bool:
        return self.duration >= MIN_SECONDS and self.msgs >= 30

    def spike(self, s: float, e: float) -> bool:
        """Chat at least 3x busier than usual in (and just after) these seconds, from more than one or two people."""
        if not self.usable():
            return False
        a, b = int(s), min(len(self.count) - 1, int(e) + WINDOW)
        if b < a:
            return False
        avg = self.count.sum() / max(1.0, self.duration)
        if self.count[a:b + 1].mean() <= max(3 * avg, 1.0):
            return False
        crowd = [len(p) for p in self.people[a:b + 1]]
        if not any(self.people):
            return True
        p_avg = sum(len(p) for p in self.people) / max(1, len(self.people))
        return sum(crowd) / len(crowd) >= max(2.0, 1.5 * p_avg)

    def hook(self, s: float, e: float) -> str:
        got, total = collections.Counter(), 0
        for t in range(int(s), min(len(self.count), int(e) + 1)):
            got.update(self.moods.get(t, {}))
            total += int(self.count[t])
        return chatmood.hook(got, total)
