"""motion — render Python scenes with Skia in parallel and stream raw frames into ffmpeg.

  motion render [scene ...] [-p PROFILE,...] [--draft] [--cut NAME] [--jobs N] [--open]
  motion gif    [scene ...] [-p PROFILE,...] [--cut NAME] [--jobs N] [--open]
  motion still  [scene] t [t ...] [--width 1920] [--sheet] [--cut NAME]
  motion probe
  motion assets [--out DIR]

What `render` and `gif` write is described in motion.yaml: the film's sections, and named profiles of videos,
posters and GIFs, each output with its own file name, size, frame rate and quality (the comments there explain every
key). `render` writes every output of the profiles listed under `default` (or -p); `gif` writes only the GIFs.
Whatever is not a deliverable (drafts, stills, 3D layer frames, palettes) goes to out/temp/.

Videos and posters of one cut come from a single render pass at the largest width and frame rate among them: one
ffmpeg process encodes every video from it, scaling down, dropping frames and cutting out sections per output, and
posters are frames of the same renders. A GIF renders its own frames (its cut, width and frame rate), section by
section, each twice: once to build the section's own palette and once to quantise with it.

A scene may define several cuts of the same pictures (`CUTS` + `use_cut`, see scenes/v08-opener.py): timelines with
their own duration and beats. An output plays the cut it names, by default "full"; --cut plays another one in every
output and adds "-<cut>" to the scene name in its file names. Times in the config (section bounds, poster moments)
are seconds or beats of the cut: "rack", "end-0.2" (a (start, length) beat stands for its start), "duration". Named
by beats, one list of sections fits every cut.
"""
import argparse
import collections
import importlib.util
import math
import multiprocessing as mp
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

import imageio_ffmpeg
import numpy as np
import skia
import yaml

from . import gfx, three
from .text import text

ROOT, OUT, TEMP = gfx.ROOT, gfx.OUT, gfx.TEMP
SCENES, CONFIG = ROOT / "scenes", ROOT / "motion.yaml"
FFMPEG = os.environ.get("FFMPEG") or imageio_ffmpeg.get_ffmpeg_exe()

# RGB (sRGB, full range) -> BT.709 limited-range 4:2:0, tagged so players do not guess
COLOR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
TAG = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
VIDEO_WIDTH, GIF_WIDTH, GIF_FPS = 1920, 1280, 20  # defaults for outputs that leave them out
SPAN = {"sections", "from", "to", "fade", "hold"}  # what plays: the whole cut, part of it, or one file per section
KEYS = {  # what each kind of output may set; anything else is a typo and stops the run before it renders
    "video": {"file", "cut", "codec", "width", "fps", "crf", "bitrate", "maxrate", "bufsize", "preset", "speed"} | SPAN,
    "poster": {"file", "cut", "t", "width", "aspect", "quality"},
    "gif": {"file", "cut", "width", "fps", "colors", "dither", "bayer_scale", "stats", "max_mb", "max_frames",
            "max_pixels"} | SPAN,
}
SECTION_KEYS = {"name", "from", "to", "hold"}
DITHERS = ("none", "bayer", "heckbert", "floyd_steinberg", "sierra2", "sierra2_4a", "sierra3", "burkes", "atkinson")
IMAGES = {".png": (skia.kPNG, 100), ".jpg": (skia.kJPEG, 92), ".webp": (skia.kWEBP, 86)}  # format, default quality
CUBIC = skia.SamplingOptions(skia.CubicResampler.Mitchell())


# ---------------------------------------------------------------- config (motion.yaml)


def bitrate(v, where="bit rate"):
    """'6M' | '800k' | 2500000 -> bits per second."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kKmM]?)", str(v).strip())
    if not m:
        sys.exit(f"{where}: {v!r} is not a bit rate (6M, 800k, ...)")
    return round(float(m[1]) * {"": 1, "k": 1e3, "m": 1e6}[m[2].lower()])


def aspect(v, where="aspect"):
    """2.35 | 1 | '16:9' -> width / height. (An unquoted 16:9 is a base-60 number to YAML: 969.)"""
    if isinstance(v, str) and (m := re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)\s*", v)):
        return float(m[1]) / float(m[2])
    if type(v) in (int, float) and 0.1 <= v <= 10:
        return float(v)
    sys.exit(f"{where}: {v!r} is not an aspect ratio (2.35, 1, or a quoted \"16:9\")")


def entries(items):
    """A section of a profile: a list of outputs, or a single one."""
    return items if isinstance(items, list) else [] if items is None else [items]


def seconds(o, *keys):
    return all(type(o.get(k, 0)) in (int, float) and o.get(k, 0) >= 0 for k in keys)


def check(kind, o, where, sections):
    """Stop on a value that cannot work, naming the entry, before anything renders. `sections`: the names the config
    defines."""
    def need(ok, msg):
        if not ok:
            sys.exit(f"{where}: {msg}")

    need(isinstance(o, dict) and isinstance(o.get("file"), str), "every output needs a `file`")
    need(not (bad := set(o) - KEYS[kind]), f"unknown {', '.join(sorted(bad))} (a {kind} takes {', '.join(sorted(KEYS[kind]))})")
    try:
        o["file"].format(scene="s", section="x")
    except (KeyError, IndexError, ValueError):
        sys.exit(f"{where}: file: the only placeholders are {{scene}} and {{section}}")
    w, fps = o.get("width"), o.get("fps")
    need(w is None or (type(w) is int and w > 0), "width: whole pixels")
    need(fps is None or (type(fps) in (int, float) and fps > 0), "fps: frames per second")
    if kind in ("video", "gif"):
        picked = o.get("sections")
        need(picked in (None, True, False) or (isinstance(picked, list) and set(map(str, picked)) <= sections),
             f"sections: true (all of them) or a list of names from {', '.join(sorted(sections)) or 'none: the config defines no sections'}")
        need(not picked or not {"from", "to"} & set(o), "sections or from / to, not both")
        need(not picked or "{section}" in o["file"], "file: needs {section}, one file per section")
        need(picked or "{section}" not in o["file"], "file: {section} without sections")
        need(seconds(o, "fade", "hold"), "fade, hold: seconds")
    if kind == "video":
        need(o.get("codec") in ENCODERS, f"codec: {' or '.join(ENCODERS)}")
        need(("crf" in o) != ("bitrate" in o), "set crf (constant quality) or bitrate (average), one of the two")
        need(type(o.get("crf", 0)) in (int, float), "crf: a number")
        need(w is None or w % 2 == 0, "width: an even number (4:2:0 video)")
        need(o["codec"] != "vp9" or ("bufsize" not in o and ("maxrate" not in o or "crf" in o)),
             "vp9: maxrate caps a crf encode (constrained quality), and bufsize is for h264")
        for k in ("bitrate", "maxrate", "bufsize"):
            if k in o:
                bitrate(o[k], f"{where}: {k}")
    elif kind == "poster":
        need(pathlib.Path(o["file"]).suffix in IMAGES, f"file: {', '.join(IMAGES)}")
        if "aspect" in o:
            aspect(o["aspect"], f"{where}: aspect")
    else:
        need(o["file"].endswith(".gif"), "file: .gif")
        need(o.get("dither", "sierra2_4a") in DITHERS, f"dither: one of {', '.join(DITHERS)}")
        need(o.get("bayer_scale", 2) in range(6), "bayer_scale: 0-5")
        need(o.get("stats", "full") in ("full", "diff"), "stats: full (every pixel) or diff (the pixels that move)")
        need(type(o.get("colors", 256)) is int and 2 <= o.get("colors", 256) <= 256, "colors: 2-256")
        need(all(type(o.get(k, 0)) in (int, float) for k in ("max_mb", "max_frames", "max_pixels")),
             "max_mb, max_frames, max_pixels: numbers (write 200000000, not 2e8)")


def load_config(path):
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as e:
        sys.exit(f"{path}: {e.strerror}")
    except yaml.YAMLError as e:
        sys.exit(f"{path}: {e}")
    profiles = cfg.get("profiles") if isinstance(cfg, dict) else None
    if not isinstance(profiles, dict) or not profiles:
        sys.exit(f"{path.name}: no profiles")
    if isinstance(cfg.get("default"), str):  # default: web, wechat
        cfg["default"] = [d.strip() for d in cfg["default"].split(",")]
    sections = cfg.setdefault("sections", []) or []
    if not isinstance(sections, list):
        sys.exit(f"{path.name}: sections: a list of {{name, from, to, hold}}")
    for i, s in enumerate(sections):
        if not (isinstance(s, dict) and "name" in s and not set(s) - SECTION_KEYS and seconds(s, "hold")):
            sys.exit(f"{path.name}: sections[{i}]: name, and optionally from, to, hold (seconds)")
    names = {str(s["name"]) for s in sections}
    if len(names) < len(sections):
        sys.exit(f"{path.name}: sections need different names")
    for name, p in profiles.items():
        if not isinstance(p, dict | None):
            sys.exit(f"{path.name}: {name}: a profile maps video / poster / gif to outputs")
        for kind, items in (p or {}).items():
            if kind not in KEYS:
                sys.exit(f"{path.name}: {name}: unknown section {kind!r} (video, poster, gif)")
            for i, o in enumerate(entries(items)):
                check(kind, o, f"{path.name}: {name}.{kind}[{i}]", names)
    for name in cfg.get("default") or []:
        if name not in profiles:
            sys.exit(f"{path.name}: default: no profile {name!r}")
    cfg["sections"] = sections
    return cfg


def select(cfg, names, kinds):
    """(kind, where, entry) for every output of the named profiles, in file order."""
    outs = []
    for name in names:
        if name not in cfg["profiles"]:
            sys.exit(f"profile {name!r}: the config has {', '.join(cfg['profiles'])}")
        for kind, items in (cfg["profiles"][name] or {}).items():
            if kind in kinds:
                outs += [(kind, f"{name}.{kind}[{i}]", o) for i, o in enumerate(entries(items))]
    return outs


# ---------------------------------------------------------------- scenes


def scene_path(name):
    p = pathlib.Path(name)
    return p.resolve() if p.suffix == ".py" else SCENES / f"{name}.py"


def all_scenes():
    return sorted(p.stem for p in SCENES.glob("*.py") if not p.name.startswith("_"))


def load(path):
    """Import a scene file as a fresh module. Returns it and its 3D layers (they register while it imports)."""
    spec = importlib.util.spec_from_file_location("scene_" + path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    three.LAYERS.clear()  # the registry belongs to the scene being loaded, not to an earlier import
    spec.loader.exec_module(mod)
    return mod, list(three.LAYERS)


def apply_cut(scene, cut):
    """Switch the scene to another of its cuts (None: the one it loads with). Returns the cut name or None."""
    if cut and cut not in getattr(scene, "CUTS", {}):
        sys.exit(f"cut {cut!r}: this scene has {sorted(getattr(scene, 'CUTS', {})) or 'no cuts'}")
    if cut:
        scene.use_cut(cut)
    return cut


def pick_cut(scene, cut, where):
    """The cut an output plays: the one it names, else "full". None for a scene without cuts (its only timeline)."""
    cuts = getattr(scene, "CUTS", {})
    if not cuts:
        return None
    if cut is None:
        return "full" if "full" in cuts else None
    if cut not in cuts:
        sys.exit(f"{where}: cut {cut!r}: this scene has {', '.join(sorted(cuts))}")
    return cut


BEAT = re.compile(r"([A-Za-z_]\w*)\s*(?:([+-])\s*(\d+(?:\.\d*)?|\.\d+))?")


def at(scene, cut, v, where):
    """Film seconds for a config time: seconds, or a beat of the cut with an optional offset ("end-0.2")."""
    if type(v) in (int, float):
        return float(v)
    first = lambda b: b[0] if isinstance(b, (tuple, list)) else b  # a (start, length) beat stands for its start
    beats = {k: first(b) for k, b in (getattr(scene, "CUTS", {}).get(cut) or {}).items()}
    beats = {k: b for k, b in beats.items() if type(b) in (int, float)} | {"duration": scene.DURATION}
    m = BEAT.fullmatch(str(v).strip())
    if not m or m[1] not in beats:
        sys.exit(f"{where}: {v!r} is not a time: seconds, or a beat of cut {cut!r} (+/- seconds): {', '.join(sorted(beats))}")
    return beats[m[1]] + (float(m[3]) * (1 if m[2] == "+" else -1) if m[2] else 0.0)


def moment(scene, cut, v, where):
    t = at(scene, cut, v, where)
    if not 0 <= t <= scene.DURATION + 1e-9:
        sys.exit(f"{where}: {v!r} = {t:g} s is not inside the {scene.DURATION:g} s cut")
    return t


def spans(scene, cut, o, sections, where):
    """(section, start, end, hold) for each file a video or GIF output writes, in seconds of the cut: one per section
    it is cut into, else one for the whole cut (or its from / to). A section's own hold wins over the output's."""
    if o.get("sections"):
        picked = [s for s in sections if o["sections"] is True or str(s["name"]) in map(str, o["sections"])]
        items = [(str(s["name"]), s.get("from", 0), s.get("to", "duration"), s.get("hold", o.get("hold", 0))) for s in picked]
    else:
        items = [(None, o.get("from", 0), o.get("to", "duration"), o.get("hold", 0))]
    out = []
    for name, a, b, hold in items:
        t0, t1 = at(scene, cut, a, where), at(scene, cut, b, where)
        if not 0 <= t0 < t1 <= scene.DURATION + 1e-9:
            sys.exit(f"{where}: {name or 'from / to'}: {t0:g}-{t1:g} s is not inside the {scene.DURATION:g} s cut")
        out.append((name, t0, t1, hold))
    return out


class Renderer:
    """One per process. A scene module defines SIZE (design units), DURATION, optional FPS, and frame(canvas, t).
    Creating it also selects the cut and prepares the scene's 3D layers (rendered once, then read from the cache)."""

    def __init__(self, path, width, fps=None, cut=None):
        self.scene, layers = load(pathlib.Path(path))
        apply_cut(self.scene, cut)
        sw, sh = getattr(self.scene, "SIZE", (1280, 720))
        self.w, self.h = width, round(width * sh / sw)
        gfx.DPR = self.dpr = width / sw
        self.info = skia.ImageInfo.Make(self.w, self.h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        three.prepare_all(layers, fps or getattr(self.scene, "FPS", 60), self.scene.DURATION, self.dpr)

    def image(self, t):
        gfx.DPR = self.dpr  # another renderer in this process may have changed it
        surf = skia.Surface.MakeRaster(self.info)
        c = surf.getCanvas()
        c.scale(self.dpr, self.dpr)
        self.scene.frame(c, t)
        return surf.makeImageSnapshot()

    def frame(self, t):
        return self.image(t).toarray(colorType=skia.kRGBA_8888_ColorType).tobytes()


_R = None


def _init(path, width, fps=None, cut=None):
    global _R
    _R = Renderer(path, width, fps, cut)


def _frame(t):
    return _R.frame(t)


def frames(pool, times, window):
    """Render times in parallel, yield in order; at most `window` frames in flight (bounded memory)."""
    it, q = iter(times), collections.deque()
    for t in it:
        q.append(pool.apply_async(_frame, (t,)))
        if len(q) >= window:
            break
    while q:
        buf = q.popleft().get()
        nxt = next(it, None)
        if nxt is not None:
            q.append(pool.apply_async(_frame, (nxt,)))
        yield buf


def to_image(buf, w, h):
    return skia.Image.fromarray(np.frombuffer(buf, np.uint8).reshape(h, w, 4).copy())


def save(img, path, quality=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt, default = IMAGES[path.suffix]
    path.write_bytes(bytes(img.encodeToData(fmt, quality or default)))


def target(file, stem, section=None):
    f = OUT / file.format(scene=stem, section=section)
    f.parent.mkdir(parents=True, exist_ok=True)
    return f


def rel(f, base=ROOT):
    """A path for messages: relative to the project when it is inside it."""
    return f.relative_to(base) if f.is_relative_to(base) else f


def even(x):
    return max(2, 2 * round(x / 2))


def hold_and_fade(n, hold, fade, fps):
    """Filters for a clip of n frames: hold its last frame `hold` seconds longer, then fade it in from black and out
    to black over `fade` seconds (the last frame fully black), so it plays on its own and loops without a jump.
    Returns them and the clip's frame count."""
    total = n + round(hold * fps)
    f = [f"tpad=stop_mode=clone:stop={total - n}"] if total > n else []
    if fade:
        f += [f"fade=t=in:d={fade:g}", f"fade=t=out:st={max(0.0, (total - 1) / fps - fade):.4f}:d={fade:g}"]
    return f, total


# ---------------------------------------------------------------- encoders


def x264(o):
    a = ["-c:v", "libx264", "-profile:v", "high", "-preset", str(o.get("preset", "slow"))]
    a += ["-crf", str(o["crf"])] if "crf" in o else ["-b:v", str(bitrate(o["bitrate"]))]
    if "maxrate" in o:  # VBV: no stretch of `bufsize` bits plays back faster than maxrate
        cap = bitrate(o["maxrate"])
        a += ["-maxrate", str(cap), "-bufsize", str(bitrate(o.get("bufsize", 2 * cap)))]
    return a + ["-movflags", "+faststart"]


def vp9(o):
    a = ["-c:v", "libvpx-vp9", "-row-mt", "1", "-deadline", "good", "-cpu-used", str(o.get("speed", 2))]
    if "crf" not in o:
        return a + ["-b:v", str(bitrate(o["bitrate"]))]  # average bit rate
    # constant quality; with maxrate, constrained quality: the same, but the bit rate stays under maxrate
    return a + ["-crf", str(o["crf"]), "-b:v", str(bitrate(o["maxrate"])) if "maxrate" in o else "0"]


ENCODERS = {"h264": x264, "vp9": vp9}


# ---------------------------------------------------------------- commands


def raw_input_args(w, h, fps):
    """ffmpeg arguments that read raw RGBA frames from stdin."""
    return ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-framerate", f"{fps:g}", "-i", "-"]


def pipe_frames(pool, times, cmd, label, jobs):
    """Render `times` and write them into ffmpeg's stdin in order."""
    n, t0 = len(times), time.time()
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i, buf in enumerate(frames(pool, times, 3 * jobs)):
        ff.stdin.write(buf)
        if i % max(1, n // 20) == 0:
            print(f"\r{label}  {i}/{n}", end="", flush=True)
    ff.stdin.close()
    if ff.wait():
        sys.exit(f"\nffmpeg failed ({ff.returncode})")
    return time.time() - t0


def export(name, sections, outs, override, jobs):
    """Write the outputs (kind, where, entry) for one scene: one render pass per cut for its videos and posters,
    then each GIF. Returns the files written."""
    path = scene_path(name)
    scene, _ = load(path)
    timelines = {}  # cut -> the scene switched to that cut, to resolve config times

    def timeline(cut):
        if cut not in timelines:
            timelines[cut] = load(path)[0]
            apply_cut(timelines[cut], cut)
        return timelines[cut]

    passes, gifs = collections.defaultdict(list), []
    for kind, where, o in outs:
        own = pick_cut(scene, o.get("cut"), where)
        cut = pick_cut(scene, override, "--cut") if override else own
        stem = path.stem if cut == own else f"{path.stem}-{cut}"
        # every time resolves now: a typo in a section stops the run before minutes of rendering, not after them
        when = (moment(timeline(cut), cut, o.get("t", "duration"), where) if kind == "poster"
                else spans(timeline(cut), cut, o, sections, where))
        if kind == "gif":
            gifs.append((cut, stem, o, when))
        else:
            passes[cut].append((kind, where, stem, o, when))
    stage, fps = getattr(scene, "SIZE", (1280, 720)), getattr(scene, "FPS", 60)
    files = []
    for cut, items in passes.items():
        files += video_pass(path, cut, items, jobs, stage, fps)
    for cut, stem, o, clips in gifs:
        files += gif(path, cut, stem, o, clips, jobs)
    return files


def video_pass(path, cut, items, jobs, stage, scene_fps):
    """Render the cut once, at the largest width and frame rate its videos and posters need. One ffmpeg process
    encodes every video from those frames: each output scales them down, thins them out and, when it is cut into
    sections, trims one file per section out of them. Posters are frames of the same renders."""
    sw, sh = stage
    videos = [(where, stem, o, clips) for kind, where, stem, o, clips in items if kind == "video"]
    posters = [(t, stem, o) for kind, _, stem, o, t in items if kind == "poster"]

    def crop_of(o):  # the share of the frame width a poster keeps
        return min(1.0, aspect(o["aspect"]) / (sw / sh)) if "aspect" in o else 1.0

    # posters alone render at the usual video width too: its 3D layers are cached, and they scale down from there
    pw = max(([o.get("width", VIDEO_WIDTH) for _, _, o, _ in videos] or [VIDEO_WIDTH])
             + [math.ceil(o["width"] / crop_of(o)) for _, _, o in posters if "width" in o])
    pfps = max([o.get("fps", scene_fps) for _, _, o, _ in videos] or [scene_fps])
    r = Renderer(path, pw, pfps, cut)  # in this process first: renders missing 3D layers before the workers start
    scene, ph = r.scene, r.h
    n = round(scene.DURATION * pfps)
    files = []
    if videos:
        cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *raw_input_args(pw, ph, pfps)]
        for where, stem, o, clips in videos:
            w, fps = o.get("width", VIDEO_WIDTH), o.get("fps", scene_fps)
            h = even(w * sh / sw)
            if pfps % fps:
                print(f"note: {where}: {fps:g} fps does not divide {pfps:g}, so the frames kept are unevenly spaced")
            size = f"{w}:{h}:" if (w, h) != (pw, ph) else ""
            for section, t0, t1, hold in clips:
                a, b = round(t0 * pfps), min(n, round(t1 * pfps))
                vf = [] if (a, b) == (0, n) else [f"trim=start_frame={a}:end_frame={b}", "setpts=PTS-STARTPTS"]
                vf += hold_and_fade(b - a, hold, o.get("fade", 0), pfps)[0]
                vf += ([f"fps={fps:g}"] if fps != pfps else []) + [
                    f"scale={size}flags=lanczos+accurate_rnd:out_color_matrix=bt709:out_range=tv", "format=yuv420p", TAG]
                f = target(o["file"], stem, section)
                cmd += ["-map", "0:v", "-vf", ",".join(vf), *ENCODERS[o["codec"]](o), *COLOR, "-an", str(f)]
                files.append(f)
        t0 = time.time()
        label = f"{path.stem}{'' if cut in (None, 'full') else f' ({cut})'}  {pw}x{ph} @{pfps:g}fps"
        with mp.get_context("spawn").Pool(jobs, _init, (str(path), pw, pfps, cut)) as pool:
            pipe_frames(pool, [i / pfps for i in range(n)], cmd, label, jobs)
        print(f"\r{label}: {n} frames, {len(files)} video{'s' * (len(files) > 1)} in {time.time() - t0:.1f}s ({jobs} workers)")
        for f in files:
            print("  " + describe(f))
    shots = {}  # frame time -> image, shared by posters of the same moment
    for t, stem, o in posters:
        if t not in shots:
            shots[t] = r.image(t)
        f = target(o["file"], stem)
        save(poster(shots[t], o), f, o.get("quality"))
        print("  " + describe(f))
        files.append(f)
    return files


def poster(img, o):
    """Crop a frame to the poster's aspect ratio (centred) and scale it to the poster's width."""
    W, H = img.width(), img.height()
    a = aspect(o["aspect"]) if "aspect" in o else W / H
    cw, ch = (H * a, H) if a < W / H else (W, W / a)
    ow = o.get("width") or round(cw)
    oh = round(ow / a)
    surf = skia.Surface(ow, oh)
    surf.getCanvas().drawImageRect(img, skia.Rect.MakeXYWH((W - cw) / 2, (H - ch) / 2, cw, ch), skia.Rect.MakeWH(ow, oh), CUBIC)
    return surf.makeImageSnapshot()


def gif(path, cut, stem, o, clips, jobs):
    """One GIF output, section by section. The frames are a pure function of t, so each section is rendered twice
    with identical results: once to build a palette from all of its frames (colours then stay put across the
    section), once to quantise with it. Error-diffusion dithering (sierra2_4a) keeps gradients the smoothest; an
    ordered one (bayer) is smaller, because its pattern does not crawl from frame to frame, so the still areas stay
    identical and only the rectangle that changed is stored."""
    fps, width = o.get("fps", GIF_FPS), o.get("width", GIF_WIDTH)
    if (100 / fps) % 1:
        print(f"note: {stem}: GIF frame delays are whole 1/100 s, so {fps:g} fps plays unevenly (10, 12.5, 20, 25 or 50 do not)")
    r = Renderer(path, width, fps, cut)  # in this process first: renders missing 3D layers, at this size and frame rate
    w, h = r.w, r.h
    dither = o.get("dither", "sierra2_4a")
    gen = f"palettegen=max_colors={o.get('colors', 256)}:stats_mode={o.get('stats', 'full')}"
    use = f"paletteuse=dither={dither}" + (f":bayer_scale={o.get('bayer_scale', 2)}" if dither == "bayer" else "") + ":diff_mode=rectangle"
    head = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *raw_input_args(w, h, fps)]
    files = []
    TEMP.mkdir(parents=True, exist_ok=True)
    with mp.get_context("spawn").Pool(jobs, _init, (str(path), width, fps, cut)) as pool, tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        for section, t0, t1, hold in clips:
            n, started = round((t1 - t0) * fps), time.time()
            pre, total = hold_and_fade(n, hold, o.get("fade", 0), fps)
            pre = ",".join(pre + ["format=rgb24"])
            times, f, pal = [t0 + i / fps for i in range(n)], target(o["file"], stem, section), os.path.join(tmp, "palette.png")
            pipe_frames(pool, times, head + ["-vf", f"{pre},{gen}", pal], f"{f.name}  palette  {n} frames", jobs)
            pipe_frames(pool, times, head + ["-i", pal, "-lavfi", f"[0:v]{pre}[s];[s][1:v]{use}", "-loop", "0", str(f)],
                        f"{f.name}  frames   {n} frames", jobs)
            mb = f.stat().st_size / 1024 / 1024
            over = [msg for limit, value, msg in (
                ("max_mb", mb, f"over {o.get('max_mb')} MB"),
                ("max_frames", total, f"over {o.get('max_frames')} frames"),
                ("max_pixels", w * h * total, f"{w * h * total / 1e6:.0f}M pixels x frames, over {o.get('max_pixels', 0) / 1e6:.0f}M"),
            ) if value > o.get(limit, math.inf)]
            print(f"\r{rel(f)}: {total} frames {w}x{h} @{fps:g}fps, {t0:.2f}-{t1:.2f}s" + (f" + {hold:g}s hold" if hold else "")
                  + f", {mb:.1f} MB, in {time.time() - started:.1f}s" + (f"   !! {'; '.join(over)}" if over else ""))
            files.append(f)
    return files


def still(name, times, width, jobs, cut, sheet=False):
    path = scene_path(name)
    scene, layers = load(path)
    apply_cut(scene, cut)
    stem = path.stem if cut is None else f"{path.stem}-{cut}"
    if sheet:  # contact sheet: evenly spaced frames in a grid with time stamps
        cols, rows = 5, 4
        times = [round(scene.DURATION * (i + 0.5) / (cols * rows), 2) for i in range(cols * rows)]
        width = 384
    sw, sh = getattr(scene, "SIZE", (1280, 720))
    w, h = width, round(width * sh / sw)
    three.prepare_all(layers, getattr(scene, "FPS", 60), scene.DURATION, width / sw)  # before the workers start
    with mp.get_context("spawn").Pool(min(jobs, len(times)), _init, (str(path), width, None, cut)) as pool:
        imgs = [to_image(b, w, h) for b in pool.map(_frame, times)]
    if not sheet:
        for t, img in zip(times, imgs):
            f = TEMP / "frames" / f"{stem}@{t:.2f}.png"
            save(img, f)
            print(rel(f))
        return
    surf = skia.Surface(cols * (w + 8) + 8, rows * (h + 30) + 8)
    c = surf.getCanvas()
    c.clear(gfx.color("#18181b"))
    for i, (t, img) in enumerate(zip(times, imgs)):
        x, y = 8 + (i % cols) * (w + 8), 8 + (i // cols) * (h + 30)
        c.drawImage(img, x, y)
        text(c, x, y + h + 18, f"{t:.2f} s", 13, color="#a1a1aa", mono=True)
    f = TEMP / "frames" / f"{stem}-sheet.png"
    save(surf.makeImageSnapshot(), f)
    print(rel(f))


def describe(f):
    """One line per output: codec, size, frame rate, duration, average bit rate (video), file size."""
    name, size = str(rel(f, OUT)), f.stat().st_size
    if f.suffix in IMAGES:
        img = skia.Image.MakeFromEncoded(skia.Data.MakeFromFileName(str(f)))
        return f"{name:44} {f.suffix[1:]:5} {img.width()}x{img.height()}  {size / 1024:,.0f} KB"
    gen = imageio_ffmpeg.read_frames(str(f))
    m = next(gen)
    gen.close()
    (w, h), d = m["size"], m["duration"]
    if f.suffix == ".gif":
        return f"{name:44} gif   {w}x{h} {m['fps']:g}fps {d:.2f}s {round(d * m['fps'])} frames  {size / 1024 / 1024:,.1f} MB"
    return f"{name:44} {m['codec']:5} {w}x{h} {m['fps']:g}fps {d:.2f}s {size * 8 / d / 1000:6,.0f} kb/s  {size / 1024:,.0f} KB"


def probe():
    """Every deliverable in out/ (out/temp/ is left out)."""
    for f in sorted(OUT.rglob("*")):
        if f.suffix in (".mp4", ".webm", ".gif", *IMAGES) and not f.is_relative_to(TEMP):
            print(describe(f))


def assets(out):
    """Rebuild assets/kmeans.png and assets/inferno-g.png from the homepage gallery (1000x516 RGBA PNGs on the CDN):
    kmeans as is; the viridis ion image re-mapped to inferno with gamma 2.4 so it glows on black."""
    import urllib.request

    get = lambda u: urllib.request.urlopen(u, timeout=30).read()
    out.mkdir(parents=True, exist_ok=True)
    (out / "kmeans.png").write_bytes(get("https://cdn.neonexus.top/docs/20260826173023945.png"))
    src = skia.Image.MakeFromEncoded(skia.Data(get("https://cdn.neonexus.top/docs/20260826173023933.png")))
    px = src.toarray(colorType=skia.kRGBA_8888_ColorType)  # unpremultiplied
    lut = lambda s: np.array([np.interp(np.linspace(0, len(s) - 1, 256), np.arange(len(s)), [c[i] for c in s]) for i in range(3)]).T
    # the same 8 stops as the site's colormapLut.ts
    viridis = lut([[68, 1, 84], [72, 35, 116], [64, 74, 138], [49, 104, 142], [38, 130, 142], [31, 157, 137], [108, 206, 89], [254, 231, 37]])
    inferno = lut([[0, 0, 4], [40, 11, 84], [101, 21, 110], [159, 42, 99], [212, 72, 66], [245, 125, 21], [250, 193, 39], [252, 255, 164]])
    rgb = px[..., :3].reshape(-1, 3).astype(np.float64)
    keys, inv = np.unique(rgb, axis=0, return_inverse=True)  # nearest viridis entry = intensity index
    idx = np.array([np.argmin(((viridis - k) ** 2).sum(1)) for k in keys])[inv.ravel()]
    g = np.clip(np.trunc((idx / 255) ** 2.4 * 255), 0, 255).astype(int)
    px[..., :3] = np.trunc(inferno[g]).reshape(px.shape[0], px.shape[1], 3).astype(np.uint8)
    save(skia.Image.fromarray(px, alphaType=skia.kUnpremul_AlphaType), out / "inferno-g.png")
    print("wrote kmeans.png, inferno-g.png ->", out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="motion", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)  # render and gif
    common.add_argument("scenes", nargs="*", help="scenes to export (default: every scene in scenes/)")
    common.add_argument("-p", "--profile", help="comma list of profiles in the config")
    common.add_argument("--cut", help="play this cut in every output (adds -<cut> to the file names)")
    common.add_argument("--config", type=pathlib.Path, default=CONFIG, help="output config (default: motion.yaml)")
    common.add_argument("--jobs", "-j", type=int, default=os.cpu_count())
    common.add_argument("--open", action="store_true", help="open the first file written (macOS)")
    r = sub.add_parser("render", parents=[common], help="write every output of the profiles (default: those under `default`)")
    r.add_argument("--draft", action="store_true", help="the `draft` profile: a quick check of the timing")
    sub.add_parser("gif", parents=[common], help="write only the GIFs of the profiles (default: every profile)")
    s = sub.add_parser("still", help="render single frames to out/temp/frames/")
    s.add_argument("args", nargs="*", help="[scene] t [t ...]")
    s.add_argument("--width", type=int, default=1920)
    s.add_argument("--sheet", action="store_true", help="contact sheet of 20 evenly spaced frames")
    s.add_argument("--jobs", "-j", type=int, default=os.cpu_count())
    s.add_argument("--cut", help="another timeline for the same pictures, if the scene defines CUTS")
    sub.add_parser("probe", help="codec, size, frame rate, duration, bit rate and file size of every deliverable in out/")
    a = sub.add_parser("assets", help="rebuild assets/ from the homepage gallery on the CDN")
    a.add_argument("--out", type=pathlib.Path, default=gfx.ASSETS)
    o = ap.parse_args(argv)

    if o.cmd in ("render", "gif"):
        cfg = load_config(o.config)
        gifs_only = o.cmd == "gif"
        if o.profile:
            names = [n.strip() for n in o.profile.split(",")]
        elif gifs_only:
            names = list(cfg["profiles"])
        else:
            names = ["draft"] if o.draft else cfg.get("default") or list(cfg["profiles"])
        outs = select(cfg, names, {"gif"} if gifs_only else set(KEYS))
        if not outs:
            sys.exit(f"nothing to write: no {'GIF' if gifs_only else 'output'} in {', '.join(names)}")
        files = [f for name in (o.scenes or all_scenes()) for f in export(name, cfg["sections"], outs, o.cut, o.jobs)]
        if o.open and files and sys.platform == "darwin":
            subprocess.run(["open", str(files[0])])
    elif o.cmd == "still":
        args = list(o.args)
        name = args.pop(0) if args and not args[0].replace(".", "", 1).isdigit() else all_scenes()[0]
        still(name, [float(t) for t in args], o.width, o.jobs, o.cut, o.sheet)
    elif o.cmd == "probe":
        probe()
    elif o.cmd == "assets":
        assets(o.out)


if __name__ == "__main__":
    main()
