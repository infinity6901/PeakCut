"""Sound events (with a stand-in tagger and a pretend download), the style A/B test, and remixing a hit. No network."""
import bz2, hashlib, io, json, os, sys, tarfile, tempfile, time
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-sa-"), DATABASE_URL="")
sys.path.insert(0, ".")
import numpy as np  # noqa: E402
from studio import abtest, brain, config, ctx, hookbank, jobs, lessons, soundevents, templates  # noqa: E402
ctx.set_uid("u_local")
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

# ---- sound events
class Ev:
    def __init__(s, name, prob): s.name, s.prob = name, prob
class Stream:
    def accept_waveform(s, sr, x): s.x = x
class Fake:
    """Hears laughter whenever the chunk is loud, and a cat otherwise."""
    def create_stream(s): return Stream()
    def compute(s, st): return [Ev("Laughter", 0.8), Ev("Cat", 0.9)] if float(np.abs(st.x).max()) > 0.5 else [Ev("Cat", 0.9), Ev("Cheering", 0.1)]
audio = np.zeros(16000 * 30, dtype=np.int16)
audio[16000 * 10: 16000 * 14] = 30000          # loud from second 10 to 14
r = soundevents.per_second(audio, tagger=Fake())
check("every kind has one value per second", all(len(v) == 30 for v in r.values()) and set(r) == set(soundevents.GROUPS))
check("laughter is heard where the sound is loud", r["laughter"][10] > 0.7 and r["laughter"][12] > 0.7)
check("silence is skipped and stays 0", r["laughter"][0] == 0 and r["laughter"][25] == 0)
check("cats are not one of the kinds", "cat" not in r)
check("label_for names the strongest sound", soundevents.label_for(r, 9, 12), "laughter")
check("label_for gives nothing for a quiet stretch", soundevents.label_for(r, 0, 5), "")
check("label_for honours the offset", soundevents.label_for(r, 0, 2, offset=10), "laughter")
check("too-short audio gives {}", soundevents.per_second(np.zeros(16000, dtype=np.int16), tagger=Fake()), {})
class Boom:
    def create_stream(s): raise RuntimeError("model broke")
check("a broken model gives {} instead of failing", soundevents.per_second(audio, tagger=Boom()), {})
check("no model downloaded: nothing", (soundevents.ready(), soundevents.per_second(audio)), (False, {}))

words = [{"w": w, "s": i * 1.0, "e": i * 1.0 + 0.4} for i, w in enumerate("so this is a long enough thing to say about the topic today folks right".split())]
lines = brain.make_lines(words, None, None, lambda s, e: soundevents.label_for(r, s + 9, e + 9))
check("lines carry the sound", [l["sound"] for l in lines][:1] in (["laughter"], [""]))
lines = brain.make_lines(words, None, None, lambda s, e: "laughter")
check("the AI sees (LAUGHTER) on those lines", "(LAUGHTER)" in brain._fmt(lines))
check("without sounds nothing is added", "(LAUGHTER)" not in brain._fmt(brain.make_lines(words)))
asked = []
brain.ask_ai = lambda prompt, *a, **k: asked.append(prompt) or ([], "m", 1)
words = [{"w": w, "s": i * 2.0, "e": i * 2.0 + 0.4} for i, w in enumerate("so this is a long enough thing to say about the topic today folks right".split())]
brain.find_clips(words, np.zeros(40, dtype=np.float32), 40, "t", "u", 3, 15, 60, sound=lambda s, e: "cheering")
check("the video prompt shows the sound and explains the labels", any("(CHEERING)" in p and "sound-detection model" in p for p in asked))

# the download: a wrong file is refused, the right one unpacked
def tar_with(files):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:bz2") as t:
        for name, data in files.items():
            i = tarfile.TarInfo(f"{soundevents.NAME}/{name}"); i.size = len(data); t.addfile(i, io.BytesIO(data))
    return b.getvalue()
class Resp(io.BytesIO):
    headers = {}
    def __enter__(self): return self
    def __exit__(self, *a): return False
import urllib.request
real_sha = soundevents.SHA256
good = tar_with({"model.int8.onnx": b"m", "class_labels_indices.csv": b"i,m,d\n"})
urllib.request.urlopen = lambda *a, **k: Resp(tar_with({"model.int8.onnx": b"evil"}))
soundevents._fetch()
check("a download with the wrong fingerprint is refused", (soundevents.ready(), "not the one" in soundevents.state["error"]), (False, True))
soundevents.SHA256 = hashlib.sha256(good).hexdigest()
urllib.request.urlopen = lambda *a, **k: Resp(good)
soundevents._fetch()
check("the right file is unpacked and ready", (soundevents.ready(), soundevents.state["error"], soundevents.status()), (True, "", "ready"))
soundevents.remove()
check("remove deletes it", soundevents.ready(), False)
soundevents.SHA256 = real_sha

# ---- ending after a reaction
ev = {"laughter": np.zeros(40, dtype=np.float32), "cheering": np.zeros(40, dtype=np.float32), "screaming": np.zeros(40, dtype=np.float32)}
ev["laughter"][18:24] = 0.9                      # laughing from second 18 to 23
check("a clip cut mid-laugh ends just after it", soundevents.snap_end(ev, 21.0), 24.4)
check("...but at most 4 seconds later", soundevents.snap_end(ev, 20.0), 24.0)
check("a clip that ends in quiet is left alone", soundevents.snap_end(ev, 10.0), 10.0)
check("a clip ending after the laugh is left alone", soundevents.snap_end(ev, 30.0), 30.0)
ev["cheering"][10:35] = 0.9
check("it never stretches more than 4 seconds", soundevents.snap_end(ev, 12.0), 16.0)
check("...nor past the longest a clip may be", soundevents.snap_end(ev, 12.0, limit=13.0), 13.0)
check("the offset is honoured", soundevents.snap_end(ev, 11.0, offset=10), 15.0)
check("no sounds, no change", (soundevents.snap_end({}, 20.0), soundevents.snap_end(None, 20.0)), (20.0, 20.0))

# ---- style A/B test
check("off by default: a clip keeps its style", abtest.assign("b-bounce", templates.get("b-bounce")["look"])[0], "b-bounce")
for bad, why in (([], "none"), (["b-bounce"], "one"), (["b-bounce", "nope"], "unknown"), (["b-bounce", "b-hype", "b-box", "b-fill", "b-word"], "five")):
    try: abtest.save(True, bad); ok = False
    except ValueError: ok = True
    check(f"a test with {why} styles is refused", ok)
abtest.save(True, ["b-bounce", "b-box"])
base = templates.clean_look(templates.get("b-bounce")["look"]); base["layout"] = "gameplay"; base["cam"] = {"x": 1, "y": 2, "w": 30, "h": 30}
seq = []
for i in range(6):
    tid, look = abtest.assign("b-bounce", base)
    seq.append(tid)
check("styles take turns", seq, ["b-bounce", "b-box"] * 3)
check("the video's layout and webcam are kept", (look["layout"], look["cam"]), ("gameplay", {"x": 1, "y": 2, "w": 30, "h": 30}))
check("the picked style's captions are used", look["cap"]["anim"], "box")
check("counts are kept", abtest.settings()["counts"], {"b-bounce": 3, "b-box": 3})
abtest.save(True, ["b-bounce", "b-hype"])
check("a new set of styles starts a new test", abtest.settings()["counts"], {})
abtest.save(False, ["b-bounce", "b-hype"])
check("switched off: unchanged again", abtest.assign("b-word", base)[0], "b-word")

# report
abtest.save(True, ["b-bounce", "b-hype"])
now = time.time()
clips = [{"id": f"c{i}", "template": "b-bounce" if i % 2 == 0 else "b-hype", "made_at": now + 1} for i in range(12)]
job = {"id": "20260101-000000-abcdef", "dir": tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]), "clips": clips, "source": {},
       "status": "done", "creator": "", "user": "u_local"}
jobs._jobs[job["id"]] = job
posts = [{"id": f"p{i}", "job": job["id"], "clip": f"c{i}", "status": "posted", "views": 100 if i % 2 == 0 else 300,
          "posted_at": now + 10, "account": "a"} for i in range(12)]
rep = abtest.report(posts)
check("each style's posts and middle views", sorted((r["id"], r["posted"], r["median"]) for r in rep["rows"]), [("b-bounce", 6, 100), ("b-hype", 6, 300)])
check("a clear winner is named", "Hype is ahead" in rep["advice"], True)
rep2 = abtest.report(posts[:4])
check("too few posts: no winner", "Not enough posts" in rep2["advice"])
for p in posts: p["views"] = 100
check("close results: no clear winner", "No clear winner" in abtest.report(posts)["advice"])

# ---- remix
brain.ask_ai = lambda prompt, schema=None, **k: ({"hooks": ["He tried it again", "He tried it again", "Check https://x.com now", "Nobody saw that coming", "Original heading here", "A fourth one here"]}, "m", 1)
hook = "Original heading here"
clips2 = [{"id": f"d{i}", "hook": hook if i == 4 else f"Heading number {i} here", "category": "fail", "score": 70, "status": "done"} for i in range(8)]
job2 = {"id": "20260101-000000-bbbbbb", "dir": job["dir"], "clips": clips2, "source": {}, "status": "done", "creator": "", "user": "u_local"}
jobs._jobs[job2["id"]] = job2
ps = [{"id": f"q{i}", "job": job2["id"], "clip": f"d{i}", "account": "a1", "status": "posted", "views": v, "posted_at": now - (10 - i) * 86400,
       "platform": "youtube", "remote_id": f"v{i}", "title": "T"} for i, v in enumerate([100, 120, 110, 105, 1000, 100, 100])]
lessons.check(ps)
rx = lessons.remixes()
check("a hit gets headings to try", [x["post"] for x in rx], ["q4"])
check("headings are clean, different from the original and not repeated", rx[0]["alts"], ["He tried it again", "Nobody saw that coming", "A fourth one here"])
made = []
jobs.copy_clip = lambda jid, cid, ch: made.append((jid, cid, ch)) or "d4-2"
try: lessons.remix("q4", "something else"); ok = False
except ValueError: ok = True
check("only a suggested heading can be used", ok)
check("a remix makes a copy with that heading", (lessons.remix("q4", "He tried it again"), made), ("d4-2", [(job2["id"], "d4", {"hook": "He tried it again"})]))
check("it can only be made once", lessons.remixes(), [])
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
