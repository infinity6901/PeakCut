"""A past YouTube stream's chat replay: read from yt-dlp's live_chat file, kept as counts only, used to mark moments
where chat got busy and to give a clip a heading. yt-dlp is replaced, so no network."""
import json, os, sys, tempfile
from pathlib import Path
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-rc-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import brain, jobs, media, replaychat  # noqa: E402
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

def line(ms, text, who):
    return json.dumps({"replayChatItemAction": {"actions": [{"addChatItemAction": {"item": {"liveChatTextMessageRenderer": {
        "message": {"runs": [{"text": text}]}, "authorExternalChannelId": who}}}}], "videoOffsetTimeMsec": str(ms)}})

rows = []
for s in range(0, 300):                              # a calm chat: one message every 2 seconds
    if s % 2 == 0:
        rows.append(line(s * 1000, "nice play", f"u{s % 7}"))
for i in range(60):                                  # then a burst at 200 s: many people laughing
    rows.append(line(200_000 + i * 90, "KEKW LUL", f"v{i % 20}"))
rows.insert(3, "this is not json")
rows.append(json.dumps({"replayChatItemAction": {"actions": [{"addChatItemAction": {"item": {"liveChatPaidMessageRenderer": {}}}}], "videoOffsetTimeMsec": "5000"}}))
f = Path(os.environ["PEAKCUT_DATA"]) / "chat.live_chat.json"
f.write_text("\n".join(rows), encoding="utf-8")

msgs = replaychat.parse(f)
check("messages are read, junk lines skipped, other kinds ignored", (len(msgs), msgs == sorted(msgs)), (210, True))
check("emoji in a message are read", replaychat._text([{"text": "hi"}, {"emoji": {"emojiId": "😂"}}]), "hi 😂")
ch = replaychat.Chat(msgs, 300)
check("enough chat to use", ch.usable())
check("the burst is a spike", ch.spike(198, 204))
check("a calm stretch is not", ch.spike(40, 60), False)
check("the burst's mood is a heading", ch.hook(199, 206), "Chat lost it")
check("a calm stretch has none", ch.hook(40, 60), "")
one = replaychat.Chat([(t, "bot", "") for t in range(0, 300, 2)] + [(200 + i * 0.1, "bot", "laugh") for i in range(80)], 300)
check("one person flooding is not a crowd", one.spike(198, 204), False)
check("a short video says nothing", replaychat.Chat(msgs, 30).spike(10, 20), False)
check("too little chat says nothing", replaychat.Chat(msgs[:10], 300).usable(), False)

# fetch, with yt-dlp stood in for
class FakeY:
    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def download(self, urls):
        Path(str(self.opts["outtmpl"]).replace("%(ext)s", "live_chat.json")).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
asked = {}
media._ydl = lambda opts: asked.update(opts) or FakeY(opts)
d = Path(tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]))
got = replaychat.fetch("https://www.youtube.com/watch?v=abc", d)
check("the replay is fetched as a live_chat subtitle without the video", (len(got), asked.get("subtitleslangs"), asked.get("skip_download")), (210, ["live_chat"], True))
check("the downloaded file is removed afterwards", list(d.glob("replaychat*")), [])
check("another site has none", replaychat.fetch("https://twitch.tv/videos/1", d), [])
def boom(opts): raise RuntimeError("no subtitles")
media._ydl = boom
check("a failed download is no chat, not an error", replaychat.fetch("https://youtu.be/abc", d), [])

# the job step
media._ydl = lambda opts: FakeY(opts)
job = {"id": "j", "source": {"type": "url", "url": "https://youtu.be/abc"}, "duration": 300}
jobs._set = lambda *a, **k: None
check("a YouTube video with a replay gets a chat", isinstance(jobs._replay_chat(job, d), replaychat.Chat))
check("an uploaded file gets none", jobs._replay_chat({"source": {"type": "file"}, "duration": 300}, d), None)
check("a Twitch link gets none", jobs._replay_chat({"source": {"type": "url", "url": "https://twitch.tv/videos/1"}, "duration": 300}, d), None)
jobs.config.REPLAY_CHAT = False
check("it can be switched off", jobs._replay_chat(job, d), None)

# the AI step marks the lines
words = [{"w": "wow", "s": 200.0, "e": 200.5}, {"w": "that", "s": 201.0, "e": 201.5}]
lines = brain.make_lines(words, None, lambda s, e: ch.spike(s, e))
check("lines in a busy stretch are marked for the AI", [l["chat"] for l in lines], [True])
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
