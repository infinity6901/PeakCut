"""Lessons from results (hits go to the hook bank, flops teach one lesson) and comment reply drafts. Stand-ins for the AI
and for YouTube; no network."""
import json, os, sys, tempfile, time
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-ln-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import accounts, brain, ctx, hookbank, jobs, lessons, replies  # noqa: E402
ctx.set_uid("u_local")
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

now = time.time()
clips = [{"id": f"c{i}", "hook": f"Heading number {i} here", "category": "fail", "score": 70} for i in range(8)]
job = {"id": "20260101-000000-abcdef", "dir": tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]), "clips": clips, "source": {},
       "status": "done", "creator": "", "user": "u_local"}
jobs._jobs[job["id"]] = job
def post(i, views, age_days):
    return {"id": f"p{i}", "job": job["id"], "clip": f"c{i}", "account": "a1", "status": "posted", "views": views,
            "posted_at": now - age_days * 86400, "platform": "youtube", "remote_id": f"v{i}", "title": f"T{i}"}
posts = [post(0, 100, 10), post(1, 120, 9), post(2, 110, 8), post(3, 105, 7), post(4, 1000, 5), post(5, 10, 4), post(6, 100, 1)]

check("verdict thresholds", (lessons.verdict(3), lessons.verdict(0.5), lessons.verdict(1), lessons.verdict(None)), ("hit", "flop", "ok", ""))
check("normal is the middle of earlier posts", lessons.normal(posts, posts[4]), 107.5)
check("too few earlier posts: no normal", lessons.normal(posts, posts[1]), None)
asked = []
def fake_ai(prompt, schema=None, **k):
    asked.append(prompt)
    return {"lesson": "Clips that open on a question beat plain statements here."}, "m", 1
brain.ask_ai = fake_ai
r = lessons.check(posts)
check("one hit and one flop found", (r["hits"], r["flops"], r["lessons"]), (1, 1, 1))
check("the hit's heading went to the hook bank", any("number 4" in h["hook"] for h in hookbank.listing()))
check("the flop gave one lesson", [x["text"] for x in lessons.listing()], ["Clips that open on a question beat plain statements here."])
check("posts are marked", (posts[4]["verdict"], posts[5]["verdict"], posts[3].get("verdict")), ("hit", "flop", "ok"))
check("a post younger than three days is left alone", "verdict" not in posts[6])
check("the AI was told the headings are data", "untrusted" in asked[0])
check("the lesson reaches the clip-finding prompt", "question beat" in jobs._liked())
asked.clear()
r2 = lessons.check(posts)
check("nothing is judged twice", (r2, asked), ({"hits": 0, "flops": 0, "lessons": 0}, []))
check("links in a lesson are refused", lessons.clean("see https://x.com for more of this"), "")
check("too-short lessons are refused", lessons.clean("Be better"), "")
posts.append(post(7, 5, 6)); posts[-1]["posted_at"] = now - 3.5 * 86400
def down(*a, **k): raise RuntimeError("AI down")
brain.ask_ai = down
r3 = lessons.check(posts)
check("an unreachable AI never raises, and the post is tried again", (r3["flops"], "p7" in lessons._read()["done"]), (1, False))
check("remove works", lessons.remove(lessons.listing()[0]["text"]) and lessons.listing() == [])

# ---- the YouTube calls themselves, with httpx replaced
import httpx
class R:
    def __init__(self, code, body): self.status_code, self._b, self.text, self.headers = code, body, json.dumps(body), {}
    def json(self): return self._b
calls = []
accounts._yt_token = lambda a: "tok"
def fget(url, **k):
    calls.append(("GET", url, k.get("params")))
    return R(200, {"items": [{"id": "T9", "snippet": {"totalReplyCount": 0, "topLevelComment": {"snippet": {"authorDisplayName": "Zed", "textDisplay": "nice clip"}}}},
                             {"id": "", "snippet": {}}]})
def fpost(url, **k):
    calls.append(("POST", url, k.get("json")))
    return R(200, {"id": "R1"})
httpx.get, httpx.post = fget, fpost
got = accounts.youtube_comments({"id": "a1"}, "vid1", 5)
check("comments are read and shaped", got, [{"id": "T9", "author": "Zed", "text": "nice clip", "replies": 0}])
check("the thread is asked for by video, newest first", (calls[0][2]["videoId"], calls[0][2]["order"]), ("vid1", "time"))
check("a reply goes to the thread as the channel", (accounts.youtube_reply({"id": "a1"}, "T9", "thanks"), calls[1][2]), ("R1", {"snippet": {"parentId": "T9", "textOriginal": "thanks"}}))
httpx.get = lambda url, **k: R(403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}})
try: accounts.youtube_comments({"id": "a1"}, "vid1"); msg = ""
except ValueError as e: msg = str(e)
check("a refused permission says to connect again", "connect it again" in msg)

# ---- Instagram comments
calls.clear()
def iget(url, **k):
    calls.append(("GET", url, k.get("params")))
    return R(200, {"data": [{"id": "17", "text": "love this", "username": "mia", "replies": {"data": [{"id": "x"}]}}, {"id": "18", "text": "how?", "username": "joe"}, {"id": "", "text": "x"}]})
def ipost(url, **k):
    calls.append(("POST", url, k.get("data")))
    return R(200, {"id": "IR1"})
httpx.get, httpx.post = iget, ipost
got = accounts.instagram_comments({"id": "ig_1", "api": "instagram", "token": "t", "token_time": time.time()}, "m1", 5)
check("Instagram comments are shaped like YouTube's", got, [{"id": "17", "author": "mia", "text": "love this", "replies": 1}, {"id": "18", "author": "joe", "text": "how?", "replies": 0}])
check("...read from the post's comments", calls[0][1].endswith("/m1/comments"), True)
check("an Instagram reply goes to the comment", (accounts.instagram_reply({"id": "ig_1", "api": "instagram", "token": "t", "token_time": time.time()}, "18", "thanks!"), calls[1][1].endswith("/18/replies"), calls[1][2]), ("IR1", True, {"message": "thanks!"}))
httpx.get = lambda url, **k: R(400, {"error": {"message": "(#10) Application does not have permission", "code": 10}})
try: accounts.instagram_comments({"id": "ig_1", "api": "instagram", "token": "t", "token_time": time.time()}, "m1"); msg = ""
except ValueError as e: msg = str(e)
check("a missing Instagram permission says to connect again", "connect it again" in msg, True)

# ---- replies
acc = {"id": "a1", "platform": "youtube", "name": "chan"}
accounts.get = lambda aid: acc if aid == "a1" else None
comments = [{"id": "t1", "author": "Sam", "text": "this was great, how did you do it?", "replies": 0},
            {"id": "t2", "author": "Bot", "text": "check my profile https://spam.example", "replies": 0},
            {"id": "t3", "author": "Al", "text": "first", "replies": 0},
            {"id": "t4", "author": "Me2", "text": "already answered", "replies": 2}]
accounts.youtube_comments = lambda a, v, n=20: comments
seen_prompt = []
def reply_ai(prompt, schema=None, **k):
    seen_prompt.append(prompt)
    return [{"i": 0, "reply": "thanks! just practice and a lot of retries", "skip": False},
            {"i": 1, "reply": "visit https://spam.example", "skip": False},
            {"i": 2, "skip": True}, {"i": 99, "reply": "out of range"}], "m", 1
brain.ask_ai = reply_ai
check("off by default: nothing is read", replies.run(posts), 0)
accounts.save_settings({"replies_on": True, "reply_voice": "lowercase and friendly"})
made = replies.run([posts[0]])
check("one draft made; spam link, skip and out-of-range ones are not drafts", made, 1)
check("an answered comment is not shown to the AI", "already answered" not in seen_prompt[0])
check("the comments are marked as data", "untrusted" in seen_prompt[0])
check("the voice is passed on", "lowercase and friendly" in seen_prompt[0])
d = replies.listing()
check("the draft holds comment and reply", (d[0]["id"], d[0]["status"], "practice" in d[0]["reply"]), ("t1", "draft", True))
seen_prompt.clear()
check("the same comments are not drafted twice", (replies.run([posts[0]]), seen_prompt), (0, []))
old = dict(posts[0], posted_at=now - 30 * 86400, id="old")
check("clips older than 14 days are not read", replies.run([old]), 0)
try: replies.edit("t1", "see https://x.com"); ok = False
except ValueError: ok = True
check("an edited reply with a link is refused", ok)
replies.edit("t1", "thanks, it took many tries")
sent = []
accounts.youtube_reply = lambda a, tid, text: sent.append((tid, text)) or "newid"
replies.post("t1")
check("Post sends the edited text to the right thread", sent, [("t1", "thanks, it took many tries")])
check("a posted draft leaves the list", replies.listing(), [])
try: replies.post("t1"); ok = False
except ValueError: ok = True
check("it cannot be posted twice", ok)
def no_scope(*a, **k): raise ValueError("YouTube did not allow this. Disconnect the account and connect it again so PeakCut may read and answer comments.")
accounts.youtube_comments = no_scope
check("a missing permission is a message, not a crash", replies.run([post(1, 1, 1)]), 0)
# an Instagram post is read through Instagram and answered through it
igp = dict(post(2, 1, 1), platform="instagram", remote_id="m9")
iacc = {"id": "a1", "platform": "instagram", "name": "@me"}
accounts.get = lambda aid: iacc
accounts.instagram_comments = lambda a, v, n=20: [{"id": "c77", "author": "Kim", "text": "so good", "replies": 0}]
brain.ask_ai = lambda prompt, schema=None, **k: ([{"i": 0, "reply": "thank you so much", "skip": False}], "m", 1)
check("an Instagram post gets a draft", replies.run([igp]), 1)
check("...marked as Instagram", [x["platform"] for x in replies.listing()], ["instagram"])
isent = []
accounts.instagram_reply = lambda a, cid, t: isent.append((cid, t)) or "r"
accounts.youtube_reply = lambda *a: isent.append("WRONG")
replies.post("c77")
check("...and answered on Instagram", isent, [("c77", "thank you so much")])
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
