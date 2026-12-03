"""What chat was saying at a moment, as one short heading, without keeping what anyone wrote.

Each chat message is only sorted into a mood (laughing, hyped, shocked, a fail, "clip it") and counted per second;
the text is thrown away. When a clip needs a heading and the AI has none (it was down, or left it empty), the mood of
the seconds the clip covers can supply one."""
from __future__ import annotations

import collections

LAUGH = {"KEKW", "LUL", "LULW", "OMEGALUL", "LMAO", "LMFAO", "LOL", "HAHA", "HAHAHA", "ICANT", "KEKL", "XD"}
HYPE = {"POG", "POGGERS", "POGU", "POGCHAMP", "POGGIES", "W", "WW", "WWW", "BIGW", "HYPE", "LETSGO", "LETSGOOO", "GOAT", "INSANE", "CRAZY"}
SHOCK = {"WHAT", "WHAT?", "HUH", "WTF", "NOWAY", "OMG", "BRO", "?", "WAIT", "HOW"}
FAIL = {"L", "LL", "LLL", "BIGL", "RIP", "F", "OOF", "SADGE", "UNLUCKY", "COPIUM"}
CLIPIT = {"CLIP", "CLIPIT", "CLIP_IT", "CLIPTHAT"}
WORDS = {"laugh": LAUGH, "hype": HYPE, "shock": SHOCK, "fail": FAIL, "clipit": CLIPIT}
EMOJI = {"laugh": "😂🤣💀", "hype": "🔥🚀🐐", "shock": "😳😱🤯"}
HOOKS = {"laugh": "Chat lost it", "hype": "Chat went wild", "shock": "Chat could not believe it",
         "fail": "That did not go well", "clipit": "Chat said clip it"}
ORDER = ("clipit", "laugh", "shock", "hype", "fail")        # who wins a tie: the clearest asks first

MIN_COUNT = 4            # at least this many messages of one mood...
MIN_SHARE = 0.2          # ...and at least this share of all the messages in those seconds


def _trim(tok: str) -> str:
    """The word without punctuation around it; a "?" is kept, since it is a mood of its own. Walked by hand: a regular
    expression for "anything but a word at either end" can take a long time on a long run of symbols."""
    keep = lambda c: c.isalnum() or c in "_?"          # noqa: E731
    i, j = 0, len(tok)
    while i < j and not keep(tok[i]):
        i += 1
    while j > i and not keep(tok[j - 1]):
        j -= 1
    return tok[i:j]


def mood(text: str) -> str:
    """The mood of one message ("" when it is plain talk). Only the first few words are read."""
    score = collections.Counter()
    for tok in (text or "").split()[:12]:
        t = _trim(tok).upper()
        if t and set(t) <= {"?"}:
            t = "?"
        for m, words in WORDS.items():
            if t in words:
                score[m] += 1
        for m, chars in EMOJI.items():
            if any(c in tok for c in chars):
                score[m] += 1
    if not score:
        return ""
    best = max(score.values())
    return next(m for m in ORDER if score.get(m) == best)


def hook(moods: dict, total: int) -> str:
    """A short heading for the stretch whose per-mood counts are `moods`, out of `total` messages. "" if no mood stands out."""
    best = max((m for m in ORDER if moods.get(m)), key=lambda m: moods[m], default="")
    if not best or moods[best] < MIN_COUNT or moods[best] < MIN_SHARE * max(1, total):
        return ""
    return HOOKS[best]
