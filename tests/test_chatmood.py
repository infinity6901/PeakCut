"""Chat moods: messages are sorted into a mood and counted, the text is not kept, and a clip with no heading gets
one from what chat felt. No network."""
import os, sys, tempfile
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-mood-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import chatmood, live  # noqa: E402
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

check("laughing emotes", chatmood.mood("KEKW KEKW"), "laugh")
check("emoji count too", chatmood.mood("😂😂"), "laugh")
check("a question mark is shock", chatmood.mood("???"), "shock")
check("clip it wins a tie", chatmood.mood("CLIP IT LOL"), "clipit")
check("plain talk has no mood", chatmood.mood("nice game today"), "")
check("only the first words are read", chatmood.mood("hello " * 20 + "KEKW"), "")
check("a stretch with enough of one mood gets its heading", chatmood.hook({"laugh": 8}, 20), "Chat lost it")
check("too few messages of a mood: no heading", chatmood.hook({"laugh": 2}, 3), "")
check("a mood lost in a busy chat: no heading", chatmood.hook({"hype": 5}, 100), "")

d = tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"])
s = live.Session({"title": "t", "uploader": "u", "dir": d, "creator": "", "ai": {}, "source": {"url": "", "name": "t"}, "options": {}, "clips": []}, {"sleep": 0, "buffer_min": 10})
for i in range(8):
    with s.lock:
        s.chat[50] += 1
        s._mood_add(50, "KEKW LUL")
s.chat[50] += 4
check("the session turns what chat felt into a heading", s.chat_hook(45, 60), "Chat lost it")
check("no text is kept, only counts", all(isinstance(v, int) for c in s.mood.values() for v in c.values()))
check("a quiet stretch has none", s.chat_hook(100, 120), "")
from studio import jobs  # noqa: E402
jobs.save = lambda j: None; jobs.submit_live = lambda fn: None
s.settings.update(style="bounce", layout="blur", look=None)
s._add_clip({"start": 46.0, "end": 58.0, "score": 80, "hook": "", "title": "t", "description": "", "hashtags": []})
check("a clip the AI gave no heading gets chat's", s.job["clips"][-1]["hook"], "Chat lost it")
s._add_clip({"start": 46.0, "end": 58.0, "score": 80, "hook": "The AI heading", "title": "t", "description": "", "hashtags": []})
check("a heading the AI wrote is kept", s.job["clips"][-1]["hook"], "The AI heading")
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
