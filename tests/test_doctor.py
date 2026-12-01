"""The setup check: every check answers, a missing tool is a fail with a fix, and a broken check does not hide the rest."""
import os, shutil, sys, tempfile
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-doc-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import doctor  # noqa: E402
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

rows = doctor.run()
check("every check answers with a level, a name and text", all(r["level"] in ("ok", "warn", "fail") and r["name"] for r in rows) and len(rows) == len(doctor.CHECKS))
real = shutil.which
shutil.which = lambda n, *a, **k: None if n in ("ffmpeg", "ffprobe") else real(n, *a, **k)
r = doctor.ffmpeg_check()
check("no ffmpeg is a fail that says how to get it", (r["level"], "winget" in r["fix"] and "brew" in r["fix"]), ("fail", True))
shutil.which = real
doctor.CHECKS = (doctor.python_check, lambda: 1 / 0, doctor.data_check)
rows = doctor.run()
check("a broken check is a warning and the others still run", ([r["level"] for r in rows][1], len(rows)), ("warn", 3))
s = doctor.summary(rows)
check("the summary counts what needs attention", (s["fail"], s["warn"] >= 1), (0, True))
check("the data folder check passes in a writable folder", doctor.data_check()["level"] in ("ok", "warn"))
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
