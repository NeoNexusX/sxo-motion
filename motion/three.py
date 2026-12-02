"""Real 3D layers with three.js.

A 3D element is an ES module in web3d/<name>.js (see web3d/globe.js). It is rendered once on the GPU by a
headless Chromium: frames come straight off the WebGL canvas as transparent PNGs (no page screenshots) into
out/temp/three/<name>-<hash>/, keyed by the module, the runner, the vendored files, size, fps, time window and
params, so editing any of them re-renders it and nothing else does. Scenes then composite the frames like footage:

    globe = Three("globe", 860, 860, start=8.05, end=12.9, spread=10.1, open=11.15)   # design units; film seconds
    def frame(c, t):
        if globe.active(t):
            globe.draw(c, t, x, y, alpha=0.9)

start / end bound the film seconds the layer is on screen (only those frames are rendered). The keyword
arguments reach the module as setup({ THREE, renderer, width, height, params }), and its render(t) receives
the film time: the scene owns the timeline, both sides use the same numbers.

Chromium: $MOTION_CHROME, else Chrome / Chromium / Edge from /Applications, else a Playwright download.
"""
import glob
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
from functools import lru_cache

import skia

from . import gfx

WEB3D, CACHE = gfx.ROOT / "web3d", gfx.TEMP / "three"
LAYERS = []  # every Three() created by the scene loaded last (motion.cli.load resets it before importing a scene)


class Three:
    def __init__(self, name, width, height, start=0.0, end=None, **params):
        self.name, self.w, self.h, self.start, self.end, self.params = name, width, height, start, end, params
        self.dir = self.fps = self.n = None
        LAYERS.append(self)

    def prepare(self, fps, duration, dpr):
        """Point at the cached frames for this output, rendering them first if needed."""
        end = self.end if self.end is not None else duration
        self.fps, self.n = fps, round((end - self.start) * fps) + 1
        pw, ph = round(self.w * dpr), round(self.h * dpr)
        h = hashlib.sha1(f"{pw}x{ph}@{fps}x{self.n}+{self.start} {json.dumps(self.params, sort_keys=True)}".encode())
        for f in sorted([WEB3D / f"{self.name}.js", WEB3D / "index.html", *(WEB3D / "vendor").glob("*.js*")]):
            h.update(f.read_bytes())
        self.dir = CACHE / f"{self.name}-{h.hexdigest()[:12]}"
        if not (self.dir / "done").exists():
            _render(self.name, pw, ph, fps, self.n, self.start, self.params, self.dir)

    def active(self, t):
        return self.start <= t <= self.start + (self.n - 1) / self.fps

    def frame(self, t):
        """The frame for film time t as a skia.Image (transparent background)."""
        return _load(str(self.dir / f"{min(self.n - 1, max(0, round((t - self.start) * self.fps))):05d}.png"))

    def draw(self, c, t, x, y, w=None, h=None, alpha=1.0):
        gfx.draw_image(c, self.frame(t), x, y, w or self.w, h or self.h, alpha)


def prepare_all(layers, fps, duration, dpr):
    """Make sure every layer of a scene has its frames for this output (rendering them first if needed)."""
    for layer in layers:
        layer.prepare(fps, duration, dpr)


@lru_cache(maxsize=4)
def _load(path):
    return skia.Image.MakeFromEncoded(skia.Data.MakeFromFileName(path))


def chrome():
    if os.environ.get("MOTION_CHROME"):
        return os.environ["MOTION_CHROME"]
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        *sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")), reverse=True),
        shutil.which("chromium") or "", shutil.which("google-chrome") or "",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise SystemExit("3D layers need Chromium: install Chrome, or set MOTION_CHROME to a Chromium binary "
                     "(e.g. after `npx playwright install chromium-headless-shell`).")


def _render(name, w, h, fps, n, t0, params, out):
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    done, error, got = threading.Event(), [], [0]

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(gfx.ROOT), **k)

        def log_message(self, *a):
            pass

        def do_GET(self):  # only the runner, the 3D modules and assets/ are reachable
            if self.path.split("?")[0].lstrip("/").split("/")[0] in ("web3d", "assets"):
                return super().do_GET()
            self.send_error(404)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if u.path == "/frame":
                (tmp / f"{int(urllib.parse.parse_qs(u.query)['i'][0]):05d}.png").write_bytes(body)
                got[0] += 1
            elif u.path == "/error":
                error.append(body.decode(errors="replace"))
                done.set()
            elif u.path == "/done":
                done.set()
            self.send_response(204)
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    gfx.TEMP.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="chrome-", dir=gfx.TEMP)
    url = f"http://127.0.0.1:{srv.server_port}/web3d/index.html?m={name}&w={w}&h={h}&fps={fps}&n={n}&t0={t0}" + (f"&p={urllib.parse.quote(json.dumps(params))}" if params else "")
    started = time.time()
    proc = subprocess.Popen([chrome(), "--headless=new", "--no-first-run", "--no-default-browser-check", "--mute-audio",
                             "--hide-scrollbars", f"--user-data-dir={profile}", f"--window-size={w},{h}",
                             "--use-angle=metal", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", url],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while not done.wait(1):
            if proc.poll() is not None:
                error.append(f"Chromium exited ({proc.returncode})")
                break
            print(f"\r3D layer {name}: {got[0]}/{n} frames", end="", flush=True)
    finally:
        proc.terminate()
        proc.wait(10)
        srv.shutdown()
        shutil.rmtree(profile, ignore_errors=True)
    if error or got[0] < n:
        raise SystemExit(f"\n3D layer {name} failed: {error[0] if error else f'{got[0]}/{n} frames'}")
    (tmp / "done").write_text(f"{w}x{h} {fps}fps {n} frames\n")
    shutil.rmtree(out, ignore_errors=True)
    tmp.rename(out)
    print(f"\r3D layer {name}: {n} frames {w}x{h} in {time.time() - started:.1f}s -> {out.relative_to(gfx.ROOT)}")
