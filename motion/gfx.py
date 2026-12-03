"""Drawing kit on top of Skia, phrased in CSS terms so a design spec ports over 1:1.

Units are design units (CSS px of the stage, 1280x720 by default). The renderer scales the canvas to the output size
and sets DPR, so offscreen layers can rasterize at full output resolution.
"""
import math
import pathlib
import re
from contextlib import contextmanager
from functools import cache

import numpy as np
import skia

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ROOT / "out"
TEMP = OUT / "temp"  # whatever is not a deliverable: drafts, stills, 3D layer frames, palettes
DPR = 1.0  # device pixels per design unit, set by the renderer (1.5 for a 1280-unit stage at 1920x1080)
OPACITY = [1.0]  # opacity of the enclosing layer() groups; `motion text` reads it to tell readable text from faded
AUDIT = False  # set by `motion text`: once() redraws every frame, so text inside it is seen at every time
PX = []  # px per design unit of the offscreen surfaces being drawn into (innermost last); the stage itself is DPR

# ---------------------------------------------------------------- color

_NAMED = {"transparent": (0, 0, 0, 0), "white": (255, 255, 255, 1), "black": (0, 0, 0, 1)}


@cache
def color(c):
    """'#rgb' | '#rrggbb[aa]' | 'rgb(...)' | 'rgba(...)' | 'white' | (r, g, b[, a]) -> ARGB int."""
    if isinstance(c, int):
        return c
    if isinstance(c, tuple):
        r, g, b, *a = c
        return skia.Color(round(r), round(g), round(b), round(255 * (a[0] if a else 1)))
    s = c.strip().lower()
    if s in _NAMED:
        return color(_NAMED[s])
    if s.startswith("#"):
        h = s[1:] if len(s) > 4 else "".join(ch * 2 for ch in s[1:])
        return skia.Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16) if len(h) == 8 else 255)
    v = [float(x) for x in re.split(r"[\s,/]+", re.match(r"rgba?\(([^)]*)\)", s).group(1)) if x]
    return color((v[0], v[1], v[2], v[3] if len(v) > 3 else 1))


def fade_color(c, a):
    """Same color with alpha multiplied by a."""
    c = color(c)
    return (c & 0xFFFFFF) | (round(((c >> 24) & 255) * max(0.0, min(1.0, a))) << 24)


# ---------------------------------------------------------------- paints, shapes, gradients

PREMUL = 1  # GradientShader flag: interpolate in premultiplied space, like CSS (no dark fringe toward `transparent`)
LINEAR = skia.SamplingOptions(skia.FilterMode.kLinear)
MIPMAP = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
NEAREST = skia.SamplingOptions(skia.FilterMode.kNearest)


def paint(fill=None, shader=None, alpha=1.0, stroke=0.0, blend=None, effect=None, blur=0.0):
    p = skia.Paint(AntiAlias=True)
    if fill is not None:
        p.setColor(color(fill))
    if shader is not None:
        p.setShader(shader)
    if alpha < 1:
        p.setAlphaf(max(0.0, alpha) * p.getAlphaf())
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
    if blend is not None:
        p.setBlendMode(blend)
    if effect is not None:
        p.setPathEffect(effect)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def rrect(x, y, w, h, r=0.0):
    """Rounded rect; r is a number or (top-left, top-right, bottom-right, bottom-left). Radii clamp like CSS 999px."""
    rr = skia.RRect()
    rs = r if isinstance(r, (tuple, list)) else (r,) * 4
    rr.setRectRadii(skia.Rect.MakeXYWH(x, y, w, h), [skia.Point(min(v, w / 2, h / 2), min(v, w / 2, h / 2)) for v in rs])
    return rr


def box(c, x, y, w, h, r=0.0, bg=None, shader=None, border=None, shadow=None, alpha=1.0):
    """CSS box: background (color or shader), border=(width, color) drawn inside the box,
    shadow=(dx, dy, blur, spread, color) outer box-shadow (clipped to outside the box, as in CSS)."""
    rr = rrect(x, y, w, h, r)
    if shadow:
        dx, dy, b, sp, col = shadow
        c.save()
        c.clipRRect(rr, skia.ClipOp.kDifference, True)
        c.drawRRect(rrect(x + dx - sp, y + dy - sp, w + 2 * sp, h + 2 * sp, (r + sp) if not isinstance(r, tuple) else r),
                    paint(col, alpha=alpha, blur=b / 2))
        c.restore()
    if bg is not None or shader is not None:
        c.drawRRect(rr, paint(bg if bg is not None else "#000", shader=shader, alpha=alpha))
    if border:
        bw, col = border
        rs = r if isinstance(r, (tuple, list)) else (r,) * 4
        c.drawRRect(rrect(x + bw / 2, y + bw / 2, w - bw, h - bw, tuple(max(0, v - bw / 2) for v in rs)), paint(col, alpha=alpha, stroke=bw))


def _stops(stops):
    cols = [color(s[0]) for s in stops]
    pos = [s[1] if len(s) > 1 else i / (len(stops) - 1) for i, s in enumerate(stops)]
    return cols, pos


def linear_gradient(x, y, w, h, angle, stops):
    """CSS linear-gradient(<angle>deg, stops) painted over the box; stops = [(color, pos 0..1), ...]."""
    a = math.radians(angle)
    dx, dy = math.sin(a), -math.cos(a)
    half = (abs(w * dx) + abs(h * dy)) / 2
    cx, cy = x + w / 2, y + h / 2
    cols, pos = _stops(stops)
    return skia.GradientShader.MakeLinear([skia.Point(cx - dx * half, cy - dy * half), skia.Point(cx + dx * half, cy + dy * half)], cols, pos, skia.TileMode.kClamp, PREMUL)


def radial_gradient(cx, cy, rx, ry, stops):
    """CSS radial-gradient(rx ry at cx cy, stops): an ellipse."""
    cols, pos = _stops(stops)
    m = skia.Matrix.MakeAll(1, 0, cx, 0, ry / rx, cy, 0, 0, 1)
    return skia.GradientShader.MakeRadial(skia.Point(0, 0), rx, cols, pos, skia.TileMode.kClamp, PREMUL, m)


def conic_gradient(cx, cy, start, stops):
    """CSS conic-gradient(from <start>deg at cx cy, stops) with stop positions in degrees."""
    cols = [color(s[0]) for s in stops]
    pos = [s[1] / 360 for s in stops]
    a = math.radians(start - 90)  # CSS 0deg points up, Skia 0deg points right
    m = skia.Matrix.MakeAll(math.cos(a), -math.sin(a), cx, math.sin(a), math.cos(a), cy, 0, 0, 1)
    return skia.GradientShader.MakeSweep(0, 0, cols, pos, skia.TileMode.kClamp, 0, 360, PREMUL, m)


# ---------------------------------------------------------------- layers & filters


def _matrix_filter(brightness, saturate):
    s = saturate
    m = np.array([[0.213 + 0.787 * s, 0.715 - 0.715 * s, 0.072 - 0.072 * s],
                  [0.213 - 0.213 * s, 0.715 + 0.285 * s, 0.072 - 0.072 * s],
                  [0.213 - 0.213 * s, 0.715 - 0.715 * s, 0.072 + 0.928 * s]]) * brightness
    rows = [*m[0], 0, 0, *m[1], 0, 0, *m[2], 0, 0, 0, 0, 0, 1, 0]
    return skia.ColorFilters.Matrix([float(v) for v in rows])


def image_filter(blur=0.0, brightness=1.0, saturate=1.0):
    """CSS `filter: blur() brightness() saturate()` (applied in that order); None if it is the identity."""
    f = skia.ImageFilters.Blur(blur, blur, skia.TileMode.kDecal) if blur > 0.01 else None
    if brightness != 1 or saturate != 1:
        f = skia.ImageFilters.ColorFilter(_matrix_filter(brightness, saturate), f)
    return f


@contextmanager
def layer(c, alpha=1.0, blur=0.0, brightness=1.0, saturate=1.0, blend=None, bounds=None, isolate=False):
    """Group with CSS opacity / filter / mix-blend-mode. Draw inside the `with` block.
    isolate=True forces an offscreen group even when fully opaque (needed for src-in tricks like background-clip: text)."""
    f = image_filter(blur, brightness, saturate)
    if alpha >= 1 and f is None and blend is None and not isolate:
        c.save()
    else:
        p = skia.Paint()
        p.setAlphaf(max(0.0, min(1.0, alpha)))
        if f is not None:
            p.setImageFilter(f)
        if blend is not None:
            p.setBlendMode(blend)
        c.saveLayer(skia.Rect(*bounds) if bounds else None, p)
    OPACITY.append(OPACITY[-1] * max(0.0, min(1.0, alpha)))
    try:
        yield c
    finally:
        OPACITY.pop()
        c.restore()


@contextmanager
def masked(c, bounds=None):
    """Draw content in the body, then call the yielded function and draw the mask (alpha) inside it:
        with masked(c) as mask:
            draw content
            with mask(): draw mask shapes
    """
    c.saveLayer(skia.Rect(*bounds) if bounds else None, None)

    @contextmanager
    def mask():
        c.saveLayer(skia.Rect(*bounds) if bounds else None, skia.Paint(BlendMode=skia.BlendMode.kDstIn))
        try:
            yield c
        finally:
            c.restore()

    try:
        yield mask
    finally:
        c.restore()


# ---------------------------------------------------------------- CSS 3D transforms of flat layers


def perspective(d):
    m = np.eye(4)
    m[3, 2] = -1 / d
    return m


def rotateX(deg):
    a = math.radians(deg)
    return np.array([[1, 0, 0, 0], [0, math.cos(a), -math.sin(a), 0], [0, math.sin(a), math.cos(a), 0], [0, 0, 0, 1]])


def rotateY(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), 0, math.sin(a), 0], [0, 1, 0, 0], [-math.sin(a), 0, math.cos(a), 0], [0, 0, 0, 1]])


def rotateZ(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0, 0], [math.sin(a), math.cos(a), 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def translate(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def scale(sx, sy=None, sz=1.0):
    return np.diag([sx, sx if sy is None else sy, sz, 1.0])


def css3d(ox, oy, *fns):
    """CSS `transform: fn1 fn2 ...` with transform-origin (ox, oy), both in the drawing's own coordinates.
    The element is flat (z = 0), so the 4x4 result collapses to a 3x3 homography Skia draws directly."""
    m = translate(ox, oy)
    for f in fns:
        m = m @ f
    m = m @ translate(-ox, -oy)
    return skia.Matrix.MakeAll(m[0, 0], m[0, 1], m[0, 3], m[1, 0], m[1, 1], m[1, 3], m[3, 0], m[3, 1], m[3, 3])


# ---------------------------------------------------------------- images, svg, offscreen


@cache
def image(name):
    """Image from assets/ (or an absolute path), decoded once per process."""
    p = pathlib.Path(name)
    return skia.Image.MakeFromEncoded(skia.Data.MakeFromFileName(str(p if p.is_absolute() else ASSETS / name)))


def draw_image(c, img, x, y, w, h, alpha=1.0, sampling=LINEAR, blend=None):
    c.drawImageRect(img, skia.Rect.MakeXYWH(x, y, w, h), sampling, paint(alpha=alpha, blend=blend))


@cache
def svg(src, w, h, col=None):
    """SVG markup or an assets/ file name, fitted into w x h (viewBox, meet) and recorded once as a Picture.
    col replaces currentColor."""
    data = src if src.lstrip().startswith("<") else (ASSETS / src).read_text()
    if col:
        data = data.replace("currentColor", col)
    dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(data.encode()))
    dom.setContainerSize(skia.Size(w, h))
    rec = skia.PictureRecorder()
    dom.render(rec.beginRecording(skia.Rect.MakeWH(w, h)))
    return rec.finishRecordingAsPicture()


def draw_svg(c, src, x, y, w, h, col=None, alpha=1.0):
    c.drawPicture(svg(src, w, h, col), skia.Matrix.Translate(x, y), paint(alpha=alpha) if alpha < 1 else None)


@contextmanager
def readable(a):
    """Bookkeeping for `motion text` only, nothing is drawn differently: text drawn inside counts as a times as
    readable (0 for a copy that is blurred out of focus, a copy's alpha when it is drawn faded later)."""
    OPACITY.append(OPACITY[-1] * max(0.0, min(1.0, a)))
    try:
        yield
    finally:
        OPACITY.pop()


@contextmanager
def offscreen(s):
    """Mark drawing into an offscreen surface at s px per design unit (raster() does it), so sizes measured on its
    canvas (the text audit) come out in design units of the drawing, not of that surface."""
    PX.append(s)
    try:
        yield
    finally:
        PX.pop()


def raster(w, h, draw, scale=None, pad=0.0):
    """Rasterize draw(canvas) for the box (-pad, -pad, w + pad, h + pad) at `scale` px per unit (default DPR).
    Returns the image; draw it back with draw_image(c, img, -pad, -pad, w + 2 * pad, h + 2 * pad)."""
    s = scale or DPR
    surf = skia.Surface(max(1, math.ceil((w + 2 * pad) * s)), max(1, math.ceil((h + 2 * pad) * s)))
    cv = surf.getCanvas()
    cv.scale(s, s)
    cv.translate(pad, pad)
    with offscreen(s):
        draw(cv)
    return surf.makeImageSnapshot()


_ONCE = {}


def once(key, w, h, draw, scale=None):
    """raster() cached per process, for layers that never change (a background, a still interface, a data image)."""
    if AUDIT:
        return raster(w, h, draw, scale)
    k = (key, w, h, scale or DPR)
    if k not in _ONCE:
        _ONCE[k] = raster(w, h, draw, scale)
    return _ONCE[k]


@cache
def noise_tile(size=220, freq=0.85, octaves=2, alpha=0.6, scale=1.0):
    """White fractal-noise tile, the same generator as SVG feTurbulence (stitched, so it tiles)."""
    def draw(c):
        p = skia.Paint(Shader=skia.PerlinNoiseShader.MakeFractalNoise(freq, freq, octaves, 0, skia.ISize(size, size)))
        p.setColorFilter(skia.ColorFilters.Matrix([0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, alpha, 0]))
        c.drawRect(skia.Rect.MakeWH(size, size), p)
    return raster(size, size, draw, scale)
