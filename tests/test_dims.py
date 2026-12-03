"""Clip scores on nine parts: kept when the AI gives them, clamped, and absent (not made up) when it does not."""
import os, sys, tempfile
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-dims-"), DATABASE_URL="")
sys.path.insert(0, ".")
from studio import ai, brain  # noqa: E402
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

base = {"score": 70, "hook": "He tried it", "title": "t", "description": "d", "hashtags": [], "reason": "r"}
c = brain._tidy({**base, "dims": {"hook": 9, "humor": 15, "emotion": -3, "clarity": 4, "payoff": "x", "replay": True, "bogus": 5}}, 1, 20)
check("marks are clamped to 0..10 and unknown or non-numbers are dropped", c.get("dims"), {"hook": 9, "humor": 10, "emotion": 0, "clarity": 4})
check("no marks from the AI: none are invented", "dims" not in brain._tidy(base, 1, 20))
check("one or two marks are not a set", "dims" not in brain._tidy({**base, "dims": {"hook": 5, "humor": 5}}, 1, 20))
check("a wrong shape is ignored", "dims" not in brain._tidy({**base, "dims": "lots"}, 1, 20))
check("the AI is asked for all nine", set(brain.SCHEMA["items"]["properties"]["dims"]["properties"]), set(brain.DIMS))
check("nine of them", len(brain.DIMS), 9)
check("the schema also converts for chat-style services", "dims" in ai._json_schema(brain.SCHEMA)["items"]["properties"])
check("the instructions name them", all(d in brain._rules(15, 60, "t") for d in brain.DIMS))
print("ALL PASSED" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
