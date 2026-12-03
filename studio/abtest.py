"""Style A/B test. Pick 2 to 4 of your styles and PeakCut rotates them over new clips (the one used least so far goes
next), then compares the views of the clips each style got. Only the caption and heading look is rotated: the layout and
webcam of the video stay as they were, so a style with a different layout can't break a clip. It never changes clips
already made. Settings live in abtest.json in the user's folder:
  {"on": false, "templates": ["b-bounce", "b-box"], "counts": {"b-bounce": 3}, "since": 1700000000}
The result is advice only; nothing switches by itself."""
from __future__ import annotations

import json
import statistics
import threading
import time

from . import config, ctx, templates

MIN_TEMPLATES, MAX_TEMPLATES = 2, 4
MIN_POSTS = 5            # posted clips per style before a winner is named
CLEAR = 1.25             # the leader needs this many times the runner-up's middle view count
_lock = threading.RLock()


def _file():
    return config.user_dir(ctx.uid()) / "abtest.json"


def _read() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    ids = [t for t in d.get("templates", []) if isinstance(t, str)]
    return {"on": bool(d.get("on")) and len(ids) >= MIN_TEMPLATES, "templates": ids,
            "counts": {k: int(v) for k, v in (d.get("counts") or {}).items() if isinstance(v, int)},
            "since": float(d.get("since") or 0)}


def _write(d: dict) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    tmp.replace(f)


def settings() -> dict:
    d = _read()
    names = {t: (templates.get(t) or {}).get("name", t) for t in d["templates"]}
    return {"on": d["on"], "templates": d["templates"], "names": names, "counts": d["counts"]}


def save(on: bool, ids) -> dict:
    ids = list(dict.fromkeys(str(i)[:12] for i in (ids or [])))
    if on:
        if not MIN_TEMPLATES <= len(ids) <= MAX_TEMPLATES:
            raise ValueError(f"Pick {MIN_TEMPLATES} to {MAX_TEMPLATES} styles to compare.")
        if any(not templates.get(i) for i in ids):
            raise ValueError("One of those styles isn't there any more.")
    with _lock:
        d = _read()
        if ids != d["templates"] or (on and not d["on"]):
            d.update(counts={}, since=time.time())        # a new set of styles is a new test
        d.update(on=bool(on), templates=ids[:MAX_TEMPLATES])
        _write(d)
    return settings()


def assign(tid: str, look: dict):
    """(template id, look) for a new clip. Off: unchanged. On: the style used least so far, wearing the video's own layout."""
    if not look:
        return tid, look
    with _lock:
        d = _read()
        if not d["on"]:
            return tid, look
        pick = min(d["templates"], key=lambda t: (d["counts"].get(t, 0), d["templates"].index(t)))
        t = templates.get(pick)
        if not t:
            return tid, look
        d["counts"][pick] = d["counts"].get(pick, 0) + 1
        _write(d)
    new = templates.clean_look(t["look"])
    for k in ("layout", "cam", "cam_src", "game_src"):
        if k in look:
            new[k] = look[k]
    return pick, new


def report(posts: list) -> dict:
    """How each style did: {"rows": [{"id","name","clips","posted","median"}], "advice": str}. `posts` are this user's
    posted posts; each is matched to its clip's style. Only clips made since the test began count."""
    from . import jobs
    d = _read()
    views = {t: [] for t in d["templates"]}
    made = dict.fromkeys(d["templates"], 0)
    for j in jobs.list_jobs():
        job = jobs.get(j["id"])
        for c in (job or {}).get("clips", []):
            if c.get("template") in made and (c.get("made_at") or 0) >= d["since"]:
                made[c["template"]] += 1
    for p in posts:
        if p.get("status") != "posted" or p.get("views") is None or (p.get("posted_at") or 0) < d["since"]:
            continue
        job = jobs.get(p.get("job"))
        c = next((c for c in (job or {}).get("clips", []) if c.get("id") == p.get("clip")), None)
        if c and c.get("template") in views:
            views[c["template"]].append(p["views"])
    rows = [{"id": t, "name": (templates.get(t) or {}).get("name", t), "clips": made[t], "posted": len(views[t]),
             "median": int(statistics.median(views[t])) if views[t] else None} for t in d["templates"]]
    advice = ""
    if d["on"] or any(r["posted"] for r in rows):
        if all(r["posted"] >= MIN_POSTS for r in rows) and len(rows) >= 2:
            ranked = sorted(rows, key=lambda r: -(r["median"] or 0))
            a, b = ranked[0], ranked[1]
            if (a["median"] or 0) >= CLEAR * max(1, b["median"] or 0):
                advice = f"{a['name']} is ahead: its clips got about {a['median']} views against {b['median']} for {b['name']}."
            else:
                advice = "No clear winner yet: the styles are close. Keep it running."
        else:
            advice = f"Not enough posts yet: each style needs {MIN_POSTS} posted clips with views."
    return {"rows": rows, "advice": advice}
