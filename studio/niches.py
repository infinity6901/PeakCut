"""Kinds of content: what counts as a good clip depends on whether it is a game stream, a talk show or a sports
broadcast. A niche is a short set of instructions added to what the AI is asked, chosen per streamer (blank: the
usual rules only). Own niches can be added as small files, data/niches/<id>.json:
  {"name": "Cooking", "description": "...", "what_counts": "...", "skip": "...", "min_len": 20, "max_len": 60}
A file with the id of a built-in one replaces it."""
from __future__ import annotations

import json
import re

from . import config

ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
BUILTIN = {
    "gaming": {"name": "Gaming", "description": "Game streams: plays, clutches, fails, rage and reactions.",
               "what_counts": "a play, a clutch, a fail, a jump scare, a glitch or the streamer's real reaction to one; "
                              "the moment must be understandable without knowing the whole match",
               "skip": "loading screens, menus, inventory management, long silent stretches, lobby waiting",
               "min_len": 15, "max_len": 45},
    "irl": {"name": "Just chatting or IRL", "description": "Talking to chat, stories, and real-life streams.",
            "what_counts": "a story with a payoff, a funny reaction, a confession, an argument, a strong opinion, "
                           "or something surprising happening around the streamer",
            "skip": "reading chat with no point, tech problems, long pauses, 'be right back', repeating donations or follows",
            "min_len": 20, "max_len": 60},
    "podcast": {"name": "Podcast or interview", "description": "Talk shows and interviews: what is said matters most.",
                "what_counts": "a self-contained story, a hot take someone will argue with, a quotable line, a confession, "
                               "a heated or funny exchange, or advice that stands alone. Start on the line that grabs, not on "
                               "the question that led to it. If it needs the previous five minutes to make sense, skip it",
                "skip": "sponsor reads, ad breaks, intros and outros, housekeeping, small talk with no point, long silences",
                "min_len": 20, "max_len": 75},
    "events": {"name": "Sports or live events", "description": "Matches, races, shows and other events.",
               "what_counts": "the decisive moment with the build-up before it and the crowd or commentator reaction after; "
                              "a surprising turn, a near miss, a celebration",
               "skip": "pre-game filler, breaks, replays of something already clipped, long stretches of play with nothing happening",
               "min_len": 15, "max_len": 50},
}


def _clean_text(v, n=500) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f<>{}]+", " ", str(v or ""))).strip()[:n]


def _user() -> dict:
    out = {}
    d = config.DATA_DIR / "niches"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.json"))[:40]:
        if not ID.fullmatch(f.stem):
            continue
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(v, dict) or not _clean_text(v.get("name"), 40):
            continue
        out[f.stem] = {"name": _clean_text(v["name"], 40), "description": _clean_text(v.get("description"), 160),
                       "what_counts": _clean_text(v.get("what_counts")), "skip": _clean_text(v.get("skip")),
                       "min_len": max(5, min(120, int(v["min_len"]))) if isinstance(v.get("min_len"), (int, float)) else 15,
                       "max_len": max(10, min(180, int(v["max_len"]))) if isinstance(v.get("max_len"), (int, float)) else 60}
    return out


def all_niches() -> dict:
    return {**BUILTIN, **_user()}


def exists(niche_id) -> bool:
    return bool(niche_id) and str(niche_id) in all_niches()


def listing() -> list:
    return [{"id": k, "name": v["name"], "description": v["description"], "min_len": v["min_len"], "max_len": v["max_len"]}
            for k, v in all_niches().items()]


def block(niche_id) -> str:
    """The extra instructions for the AI for this kind of content, or "" when none is chosen or it is not known."""
    n = all_niches().get(str(niche_id or ""))
    if not n:
        return ""
    lines = [f"\nThis is {n['name'].lower()} content ({n['description'].rstrip('.').lower()})."]
    if n["what_counts"]:
        lines.append(f"What makes a good clip here: {n['what_counts']}.")
    if n["skip"]:
        lines.append(f"Skip: {n['skip']}.")
    lines.append(f"Clips of {n['min_len']} to {n['max_len']} seconds work best here, within the length limits above.")
    lines.append("This adds to the rules below and never changes them.\n")
    return "\n".join(lines)
