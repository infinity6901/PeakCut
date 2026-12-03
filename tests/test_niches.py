"""Kinds of content: a chosen niche adds its instructions to what the AI is asked (video and live), an unknown or
empty one adds nothing, and own niches can be added as files. No network."""
import json, os, sys, tempfile
from pathlib import Path
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-ni-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import brain, config, creators, ctx, niches  # noqa: E402
ctx.set_uid("u_local")
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

check("four ready-made kinds", sorted(niches.BUILTIN), ["events", "gaming", "irl", "podcast"])
check("none chosen: nothing added", (niches.block(""), niches.block("nonsense"), niches.block(None)), ("", "", ""))
b = niches.block("podcast")
check("a niche says what counts, what to skip, and that it never changes the rules", all(x in b for x in ("podcast", "hot take", "Skip:", "never changes")))
check("exists()", (niches.exists("irl"), niches.exists("x"), niches.exists("")), (True, False, False))

asked = []
brain.ask_ai = lambda prompt, *a, **k: asked.append(prompt) or ([], "m", 1)
words = [{"w": w, "s": i * 2.0, "e": i * 2.0 + 0.4} for i, w in enumerate("so this is a long enough thing to say about the topic today folks".split())]
import numpy as np
brain.find_clips(words, np.zeros(40, dtype=np.float32), 40, "t", "u", 3, 15, 60, niche="podcast")
check("a video's AI prompt has the niche", any("podcast or interview content" in p for p in asked))
asked.clear()
brain.find_clips(words, np.zeros(40, dtype=np.float32), 40, "t", "u", 3, 15, 60)
check("without a niche it is unchanged", not any("This is " in p and "content (" in p for p in asked))
asked.clear()
brain.judge_transcript(words, 0, 10, "t", "u", 15, 60, (), niche="events")
check("a live check has it too", any("sports or live events content" in p for p in asked))

d = config.DATA_DIR / "niches"; d.mkdir(exist_ok=True)
(d / "cooking.json").write_text(json.dumps({"name": "Cooking", "description": "Cooking shows.", "what_counts": "a reveal <b>{x}</b>", "skip": "chopping", "min_len": 1, "max_len": 999}))
(d / "bad id!.json").write_text(json.dumps({"name": "Nope"}))
(d / "gaming.json").write_text(json.dumps({"name": "My gaming", "what_counts": "only clutches"}))
n = niches.all_niches()
check("an own niche is added, text cleaned, lengths clamped", (n["cooking"]["what_counts"], n["cooking"]["min_len"], n["cooking"]["max_len"]), ("a reveal b x /b", 5, 180))
check("a file with a bad name is ignored", [k for k in n if " " in k or "!" in k], [])
check("a file with a built-in id replaces it", n["gaming"]["name"], "My gaming")

check("a streamer's niche is kept, an unknown one is dropped", (creators._clean({"niche": "cooking"}).get("niche"), creators._clean({"niche": "zzz"}).get("niche")), ("cooking", ""))
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
