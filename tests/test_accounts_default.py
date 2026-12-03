"""Sign-in is on unless PEAKCUT_ACCOUNTS says 0 (or false, no, off). Reads config in a fresh process for each value."""
import os, subprocess, sys

fails = []


def check(n, got, want=True):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


def accounts(value):
    env = {k: v for k, v in os.environ.items() if k != "PEAKCUT_ACCOUNTS"}
    if value is not None:
        env["PEAKCUT_ACCOUNTS"] = value
    env.update(DATABASE_URL="", PYTHONPATH=".")
    p = subprocess.run([sys.executable, "-c", "from studio import config; print(config.ACCOUNTS)"], env=env,
                       capture_output=True, text=True, timeout=60)
    return p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-200:]


check("sign-in is on when nothing is set", accounts(None), "True")
check("1 keeps it on", accounts("1"), "True")
check("an empty value keeps it on", accounts(""), "True")
for v in ("0", "false", "No", "OFF", " 0 "):
    check(f"{v!r} turns it off", accounts(v), "False")

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
