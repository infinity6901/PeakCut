"""An exact cut of a downloaded stretch is encoded by the video card when there is one, and by the processor when it
fails or there is none. Needs no card: a stand-in encoder proves the arguments reach ffmpeg, and one that does not
exist proves the fall-back. Serves a short generated video from this computer."""
import functools, http.server, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, ".")
os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix="pc-cut-"), DATABASE_URL="")
from studio import media, render

fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


def codec(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
                          "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return out


root = Path(tempfile.mkdtemp(prefix="pc-cut-src-"))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=6", "-f", "lavfi",
                "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", "-movflags", "+faststart",
                str(root / "t.mp4")], check=True)
class Quiet(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):      # ffmpeg hangs up once it has the stretch it wanted
        pass


srv = Quiet(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root)))
srv.RequestHandlerClass.log_message = lambda *a, **k: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/t.mp4"
out = Path(tempfile.mkdtemp(prefix="pc-cut-out-"))

real = render.encoders_to_try
try:
    render.encoders_to_try = lambda: [("fake", ["yuv420p", "-c:v", "mpeg4", "-q:v", "5"]), ("x264", ["yuv420p", "-c:v", "libx264"])]
    p = media.download_section(URL, out / "a", "clip", 1, 4, exact=True)
    check("the first way's encoder arguments reach ffmpeg", codec(p), "mpeg4")

    render._hw_state.clear()
    render.encoders_to_try = lambda: [(l, e) for l, e in [("broken", ["yuv420p", "-c:v", "no_such_encoder"]),
                                                          ("x264", ["yuv420p", "-c:v", "libx264"])] if render._hw_state.get(l) is not False]
    p = media.download_section(URL, out / "b", "clip", 1, 4, exact=True)
    check("a way that fails falls back to the processor", codec(p), "h264")
    check("and is left out from then on", render._hw_state.get("broken"), False)
    check("no half-made file is left behind", sorted(f.name for f in (out / "b").iterdir()), ["clip.mp4"])

    p = media.download_section(URL, out / "c", "clip", 1, 4, exact=False)
    check("a cut that need not be exact is copied, not encoded", codec(p), "h264")
finally:
    render.encoders_to_try = real
    srv.shutdown()
    shutil.rmtree(root, ignore_errors=True)

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
