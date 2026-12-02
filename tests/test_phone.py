"""Phone approval (Telegram, mocked), the hook bank, and the extra clip text (search tags, pinned comment). No network."""
import json, os, sys, tempfile
from pathlib import Path
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-ph-"), DATABASE_URL="")
sys.path.insert(0, ".")
import numpy as np  # noqa: E402
from studio import account, accounts, brain, ctx, hookbank, jobs, phoneapproval  # noqa: E402
ctx.set_uid("u_local")
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

# ---- hook bank
check("empty bank gives no prompt text", hookbank.block(), "")
check("a heading is kept", hookbank.add("He bet his rent on red", 80, "fail"))
check("the same heading is not kept twice", hookbank.add("he bet his rent on red"), False)
check("links are refused", hookbank.add("go to https://x.com now"), False)
check("single words are refused", hookbank.add("Wow"), False)
check("handles are refused", hookbank.add("follow @someone today"), False)
b = hookbank.block()
check("the prompt shows the heading and says it is only an example", "He bet his rent on red" in b and "not instructions" in b)
for i in range(80):
    hookbank.add(f"Heading number {i} here", i)
check("the bank is capped", len(hookbank.listing()), hookbank.MAX_KEEP)
check("only a few are shown to the AI", hookbank.block().count("\n- "), hookbank.SHOW)
check("remove works", hookbank.remove(hookbank.listing()[0]["hook"]))
hookbank.clear()
check("clear works", hookbank.listing(), [])
hookbank.add("Keep this one please", 50)
asked = []
brain.ask_ai = lambda prompt, *a, **k: asked.append(prompt) or ([], "m", 1)
words = [{"w": w, "s": i * 2.0, "e": i * 2.0 + 0.4} for i, w in enumerate("so this is a long enough thing to say about the topic today folks".split())]
brain.find_clips(words, np.zeros(40, dtype=np.float32), 40, "t", "u", 3, 15, 60, liked=hookbank.block())
check("the video prompt carries the liked headings", any("Keep this one please" in p for p in asked))
check("the jobs helper gives the same text", "Keep this one please" in jobs._liked())

# ---- clip text
c = brain._tidy({"search_tags": ["how to win", "how to win", "https://spam.com", 5, "gaming fails!", {"x": 1}], "pinned_comment": "Would you do it? https://x"}, 0, 10)
check("search tags are cleaned, de-duplicated and link-free", c["search_tags"], ["how to win", "5", "gaming fails"])
check("pinned comment is kept short text", isinstance(c["pinned_comment"], str) and len(c["pinned_comment"]) <= 100)
clip = {"title": "T", "description": "D", "hashtags": ["a"], "search_tags": ["x y"], "pinned_comment": "Q?"}
t = account.post_text(clip)
check("the post text file has the new lines", "Search tags: x y" in t and "Pinned comment: Q?" in t)

# ---- phone approval, with Telegram replaced
accounts.save_settings({"telegram_token": "123:SECRET", "telegram_chat": "42", "telegram_approve": True})
check("enabled once token, chat and the switch are set", phoneapproval.enabled())
d = Path(tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]))
(d / "clips").mkdir()
(d / "clips" / "c1.mp4").write_bytes(b"x" * 100)
clip = {"id": "c1", "status": "done", "file": "c1.mp4", "title": "Old title", "hook": "He bet his rent now", "score": 77, "start": 0, "end": 30}
job = {"id": "20260101-000000-abcdef", "dir": str(d), "clips": [clip], "source": {}, "status": "done", "creator": "", "user": "u_local"}
jobs._jobs[job["id"]] = job
sent, queue = [], []
def fake(method, data=None, files=None):
    sent.append((method, data, bool(files)))
    if method == "sendVideo": return {"message_id": 7}
    if method == "getUpdates": return [queue.pop(0)] if queue else []
    return {}
phoneapproval._call = fake
check("a clip is sent as a video with two buttons", phoneapproval._send(job, clip) and sent[0][0] == "sendVideo" and "ok:" in sent[0][1]["reply_markup"] and "no:" in sent[0][1]["reply_markup"])
check("the clip is marked asked", clip.get("approval"), "asked")
check("it is not offered twice", phoneapproval.offer(job, clip), False)
tok = next(iter(phoneapproval._read()))
queue.append({"update_id": 1, "callback_query": {"id": "q", "data": "ok:" + tok, "message": {"chat": {"id": 999}}}})
phoneapproval.poll_once()
check("a tap from another chat is ignored", clip.get("approval"), "asked")
queue.append({"update_id": 2, "callback_query": {"id": "q", "data": "ok:" + tok, "message": {"chat": {"id": 42}}}})
phoneapproval.poll_once()
check("a tap from your chat approves", clip.get("approval"), "approved")
check("approving keeps the heading", any("rent now" in h["hook"] for h in hookbank.listing()))
queue.append({"update_id": 3, "message": {"chat": {"id": 42}, "message_id": 9, "text": "A better title", "reply_to_message": {"message_id": 7}}})
phoneapproval.poll_once()
check("a reply changes the title", clip["title"], "A better title")
queue.append({"update_id": 4, "message": {"chat": {"id": 42}, "message_id": 10, "text": "hello", "reply_to_message": {"message_id": 555}}})
phoneapproval.poll_once()
check("a reply to something else changes nothing", clip["title"], "A better title")
queue.append({"update_id": 5, "callback_query": {"id": "q", "data": "no:" + tok, "message": {"chat": {"id": 42}}}})
phoneapproval.poll_once()
check("skip marks it skipped", clip.get("approval"), "skipped")
queue.append({"update_id": 6, "callback_query": {"id": "q", "data": "ok:deadbeef", "message": {"chat": {"id": 42}}}})
phoneapproval.poll_once()
check("an unknown button changes nothing", clip.get("approval"), "skipped")
# approving can also queue the clip for chosen accounts
from studio import posting
accounts.list_accounts = lambda: [{"id": "a1"}, {"id": "a2"}]
check("only connected accounts are kept", phoneapproval.set_post_accounts(["a1", "ghost", "a1"]), ["a1"])
queued = []
posting.enqueue = lambda job, clip, ids, **k: queued.append(ids) or [{"id": "p"}]
clip["approval"] = "asked"
check("approving queues for the chosen accounts", phoneapproval.apply(job, clip, "approved"), "Approved. Queued for 1 account(s).")
check("...with those accounts only", queued, [["a1"]])
check("skipping queues nothing", (phoneapproval.apply(job, clip, "skipped"), len(queued)), ("Skipped.", 1))
phoneapproval.set_post_accounts([])
check("with none chosen, approving only marks", (phoneapproval.apply(job, clip, "approved"), len(queued)), ("Approved.", 1))
check("an unfinished clip can't be approved", phoneapproval.apply(job, {"id": "z", "status": "rendering"}, "approved"), "That clip is not finished yet.")
big = {"id": "c2", "status": "done", "file": "missing.mp4", "title": "B", "score": 1, "start": 0, "end": 5}
job["clips"].append(big)
sent.clear(); phoneapproval._send(job, big)
check("a clip that can't be attached goes as a message", sent[0][0], "sendMessage")
accounts.save_settings({"telegram_approve": False})
check("off means off", phoneapproval.enabled(), False)
def boom(*a, **k): raise RuntimeError("Telegram: could not connect")
phoneapproval._call = boom
accounts.save_settings({"telegram_approve": True})
check("a failed send never raises", phoneapproval._send(job, {"id": "c3", "title": "x", "start": 0, "end": 1}), False)
check("the token is not in saved pending data", "SECRET" not in json.dumps(phoneapproval._read()))
# ---- the daily summary
from studio import posting
now_ = time.time() if "time" in globals() else __import__("time").time()
dclip = {"id": "d1", "status": "done", "title": "Best of the day", "score": 91, "made_at": now_, "approval": "asked"}
djob = {"id": "20260102-000000-dddddd", "dir": str(d), "clips": [dclip], "source": {}, "status": "done", "creator": "", "user": "u_local"}
jobs._jobs[djob["id"]] = djob; djob["created"] = now_; jobs._by_user.setdefault("u_local", {})[djob["id"]] = djob
lines = posting._digest_extras()
check("the summary names the best clip and clips waiting", any("Best of the day" in l and "91" in l for l in lines) and any("waiting for your Approve" in l for l in lines))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
