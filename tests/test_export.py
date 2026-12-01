"""Downloading many clips: each video comes with a .txt of its title, description and hashtags, for posting by hand."""
import os, sys, tempfile, zipfile
from pathlib import Path
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-exp-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import account, ctx, jobs  # noqa: E402
ctx.set_uid("u_local")
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

check("title, description and tags, in that order", account.post_text({"title": "T", "description": "D", "hashtags": ["a", "#b"]}), "T\n\nD\n\n#a #b")
check("tags already in the description are not repeated", account.post_text({"title": "T", "description": "D #a #b", "hashtags": ["a", "b"]}), "T\n\nD #a #b")
check("a clip with nothing has no text", account.post_text({}), "")
check("it is cut at the limit", len(account.post_text({"description": "x" * 5000})), 2200)

d = Path(tempfile.mkdtemp(dir=os.environ["PEAKCUT_DATA"]))
(d / "clips").mkdir()
(d / "clips" / "c1.mp4").write_bytes(b"x"); (d / "clips" / "c2.mp4").write_bytes(b"y")
job = {"id": "j", "dir": str(d), "clips": [
    {"id": "c1", "status": "done", "file": "c1.mp4", "title": "First one", "description": "Wow", "hashtags": ["gaming"]},
    {"id": "c2", "status": "done", "file": "c2.mp4", "title": "", "description": "", "hashtags": []}]}
jobs.get = lambda jid: job if jid == "j" else None
z = zipfile.ZipFile(account.zip_clips([("j", "c1"), ("j", "c2")]))
names = sorted(z.namelist())
check("the zip has each video, and a text only for the clip that has one", (len([n for n in names if n.endswith(".mp4")]), len([n for n in names if n.endswith(".txt")])), (2, 1))
txt = next(n for n in names if n.endswith(".txt"))
check("the text sits beside its video and reads as written", (txt[:-4] + ".mp4" in names, z.read(txt).decode()), (True, "First one\n\nWow\n\n#gaming"))
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
