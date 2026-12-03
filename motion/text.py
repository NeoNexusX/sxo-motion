"""Text that renders like Chrome: HarfBuzz shaping, CSS font-family fallback per character, letter-spacing,
line wrapping with CJK punctuation rules. Glyphs are drawn as filled outlines.

Why not SkParagraph / glyph masks: SkParagraph always hints, and on macOS hinting switches on CoreText "font
smoothing" (thicker strokes), and Skia's cached glyph masks add a contrast boost that skia-python cannot turn off.
Chrome's `-webkit-font-smoothing: antialiased` text measured ~8-15% lighter than either; filled outlines match it
(same ink within 1%), stay sharp under 3D transforms, and take any paint (gradients, alpha) directly.
"""
import math
import struct
from functools import cache, lru_cache

import skia
import uharfbuzz as hb

from . import gfx
from .gfx import ASSETS, color

SANS, MONO = "Poppins", "JetBrainsMono"  # assets/fonts/<Family>-<weight>.woff2|.ttf|.otf; a scene may pick others
SEEN = None  # `motion text` sets a list here: every piece of text drawn on screen, see note()
FALLBACK = ("PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",  # CJK: first installed wins
            "Apple Symbols", "Noto Sans Symbols 2", "Segoe UI Symbol")

NO_START = set("，。、；：？！）」』】》〉〕｝…—～·％‰°′″℃,.;:?!)]}%")  # may not begin a line
NO_END = set("（「『【《〈〔｛([{")  # may not end a line


# ---------------------------------------------------------------- fonts


@cache
def _project_faces():
    fm = skia.FontMgr.RefDefault()
    out = {}
    for f in sorted((ASSETS / "fonts").iterdir()):
        if f.suffix in (".woff2", ".woff", ".ttf", ".otf"):
            fam, _, w = f.stem.partition("-")
            out[fam, int(w or 400)] = fm.makeFromFile(str(f), 0)
    return out


@cache
def face(family, weight=400):
    """Typeface by family name: project fonts (nearest weight) first, then installed fonts. None if missing."""
    own = [(abs(w - weight), tf) for (fam, w), tf in _project_faces().items() if fam == family]
    if own:
        return min(own, key=lambda p: p[0])[1]
    tf = skia.FontMgr.RefDefault().matchFamilyStyle(family, skia.FontStyle(weight, 5, skia.FontStyle.kUpright_Slant))
    return tf if tf is not None and tf.getFamilyName() == family else None


@cache
def chain(mono, weight):
    """The CSS font-family list, resolved: primary font, then the installed fallbacks."""
    return tuple(tf for tf in (face(MONO if mono else SANS, weight), *(face(f, weight) for f in FALLBACK)) if tf is not None)


def use_fonts(sans=None, mono=None):
    """The film's typefaces, by family name: files in assets/fonts/<Family>-<weight>.woff2 first, then installed fonts.
    Call it at the top of a scene, before anything is drawn; CJK and symbols still fall back per character."""
    global SANS, MONO
    for name in (sans, mono):
        if name and not (face(name, 400) or face(name, 600)):
            raise SystemExit(f"font {name!r}: neither in assets/fonts/ nor installed")
    SANS, MONO = sans or SANS, mono or MONO
    chain.cache_clear()
    shape.cache_clear()
    _layout.cache_clear()


_OUTLINES = {b"glyf", b"loca", b"CFF ", b"CFF2", b"sbix", b"CBDT", b"CBLC", b"EBDT", b"EBLC", b"SVG ", b"hdmx", b"VORG"}


_HB, _FONTS = {}, {}  # keyed by typeface uniqueID (skia.Typeface is not hashable)


def _hb(tf):
    if (key := tf.uniqueID()) not in _HB:
        _HB[key] = _make_hb(tf)
    return _HB[key]


def _make_hb(tf):
    """HarfBuzz font built from the typeface's tables (works for woff2 and system collections alike;
    outline tables are left out because shaping does not need them)."""
    tabs = sorted((t.to_bytes(4, "big"), bytes(tf.copyTableData(t))) for t in tf.getTableTags())
    tabs = [(tag, data) for tag, data in tabs if tag not in _OUTLINES]
    head, body, off = [struct.pack(">IHHHH", 0x00010000, len(tabs), 0, 0, 0)], [], 12 + 16 * len(tabs)
    for tag, data in tabs:
        head.append(struct.pack(">4sIII", tag, 0, off, len(data)))
        body.append(data + b"\0" * (-len(data) % 4))
        off += len(body[-1])
    face_ = hb.Face(b"".join(head + body))
    font = hb.Font(face_)
    font.scale = (face_.upem, face_.upem)
    return font, face_.upem


def _glyph(tf, size, gid):
    """Outline of one glyph at this size, origin on the baseline (cached)."""
    if (key := (tf.uniqueID(), size, gid)) not in _FONTS:
        f = skia.Font(tf, size)
        f.setHinting(skia.FontHinting.kNone)
        _FONTS[key] = f.getPath(gid) or skia.Path()
    return _FONTS[key]


@cache
def _paint(col):
    return skia.Paint(AntiAlias=True, Color=color(col))


def _outline(glyphs):
    """glyphs: [(typeface, size, glyph id, x, y)] -> filled paths, one per font (contour directions differ by font)."""
    paths = {}
    for tf, size, gid, x, y in glyphs:
        paths.setdefault(tf.uniqueID(), skia.Path()).addPath(_glyph(tf, size, gid), x, y)
    return list(paths.values())


# ---------------------------------------------------------------- shaping


class Shaped:
    """One style of text: glyphs [(typeface, size, gid, x, y, char index)] and x[i] = where character i starts
    (x[-1] is the advance width, letter-spacing after every character included, as in Chrome)."""

    __slots__ = ("glyphs", "x", "paths")

    def __init__(self, glyphs, x):
        self.glyphs, self.x = glyphs, x
        self.paths = _outline([g[:5] for g in glyphs])


@lru_cache(maxsize=8192)
def shape(s, size, weight=400, mono=False, ls=0.0):
    faces = chain(mono, weight)
    pick = []
    for ch in s:  # per character: the first font that has it; spaces stay with the current font
        if pick and ch.isspace() and faces[pick[-1]].unicharToGlyph(ord(ch)):
            pick.append(pick[-1])
        else:
            pick.append(next((k for k, tf in enumerate(faces) if tf.unicharToGlyph(ord(ch))), 0))
    glyphs, x, pen, i = [], [None] * (len(s) + 1), 0.0, 0
    while i < len(s):
        j = i
        while j < len(s) and pick[j] == pick[i]:
            j += 1
        tf = faces[pick[i]]
        font, upem = _hb(tf)
        k = size / upem
        buf = hb.Buffer()
        buf.add_codepoints([ord(ch) for ch in s[i:j]])
        buf.guess_segment_properties()
        hb.shape(font, buf, {} if ls == 0 else {"liga": False, "clig": False})  # CSS: no ligatures when letter-spaced
        prev = None
        for info, p in zip(buf.glyph_infos, buf.glyph_positions):
            if info.cluster != prev:
                if prev is not None:
                    pen += ls * (info.cluster - prev)
                x[i + info.cluster] = pen
                prev = info.cluster
            glyphs.append((tf, size, info.codepoint, pen + p.x_offset * k, -p.y_offset * k, i + info.cluster))
            pen += p.x_advance * k
        pen += ls * ((j - i) - (prev if prev is not None else 0))
        i = j
    x[-1] = pen
    for n in range(len(s) - 1, -1, -1):  # characters merged into a cluster start where the cluster starts
        if x[n] is None:
            x[n] = x[n + 1] if n + 1 < len(s) and x[n + 1] is not None else pen
    return Shaped(glyphs, x)


def measure(s, size, weight=400, mono=False, ls=0.0):
    """Advance width of one line."""
    return shape(s, size, weight, mono, ls).x[-1] if s else 0.0


def note(c, s, size, weight, mono, ls, alpha, x, y, w, gradient=False):
    """For `motion text`: record a piece of text if any of it is inside the clip, with its size on screen in design
    units (the canvas transforms applied, DPR taken out) and its opacity times that of the enclosing layer() groups.
    Drawing does not depend on it; SEEN is None unless the text audit runs."""
    m = c.getTotalMatrix()
    box = m.mapRect(skia.Rect.MakeLTRB(x, y - size, x + max(w, 1.0), y + 0.3 * size))
    if not box.intersect(skia.Rect.Make(c.getDeviceClipBounds())):
        return
    a, b = m.mapXY(x, y), m.mapXY(x, y - size)
    on_screen = math.hypot(a.x() - b.x(), a.y() - b.y()) / (gfx.PX[-1] if gfx.PX else gfx.DPR)
    SEEN.append((s, size, weight, mono, ls, round(on_screen, 2), round(alpha * gfx.OPACITY[-1], 3), gradient))


def _alpha(col):
    return ((color(col) >> 24) & 255) / 255


def text(c, x, y, s, size, weight=400, color="#fff", mono=False, ls=0.0, align="left", paint=None):
    """One line with its baseline at y; x is the left / center / right edge. paint (e.g. a gradient shader)
    overrides color. Returns the width."""
    if not s:
        return 0.0
    sh = shape(s, size, weight, mono, ls)
    w = sh.x[-1]
    x0 = x - {"left": 0, "center": w / 2, "right": w}[align]
    p = _paint(color)
    if paint is not None:  # shaders stay in the caller's coordinates (gradient text)
        p = skia.Paint(paint)
        if (sh_ := p.getShader()) is not None:
            p.setShader(sh_.makeWithLocalMatrix(skia.Matrix.Translate(-x0, -y)))
    if SEEN is not None:
        note(c, s, size, weight, mono, ls, p.getAlphaf(), x0, y, w, gradient=p.getShader() is not None)
    c.save()
    c.translate(x0, y)
    for path in sh.paths:
        c.drawPath(path, p)
    c.restore()
    return w


# ---------------------------------------------------------------- paragraphs


def _cjk(ch):
    o = ord(ch)
    return 0x2E80 <= o <= 0x9FFF or 0x3000 <= o <= 0x303F or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF


def _can_break(a, b):
    if b.isspace() or b in NO_START or a in NO_END:
        return False
    return a.isspace() or _cjk(a) or _cjk(b)


@lru_cache(maxsize=512)
def _layout(runs, width):
    """Styled runs (text, size, weight, color, mono, ls, shift) -> lines of glyphs
    [(run, typeface, size, gid, x, y, flat char index)], greedy line breaking like a browser."""
    shaped = [shape(r[0], r[1], r[2], r[4], r[5]) for r in runs]
    flat = [(ri, ci) for ri, r in enumerate(runs) for ci in range(len(r[0]))]
    chars = "".join(r[0] for r in runs)
    adv = [shaped[ri].x[ci + 1] - shaped[ri].x[ci] for ri, ci in flat]
    units, start = [], 0
    for i in range(1, len(chars)):
        if _can_break(chars[i - 1], chars[i]):
            units.append((start, i))
            start = i
    units.append((start, len(chars)))
    lines, cur, cur_w = [], [], 0.0
    for a, b in units:
        e = b
        while e > a and chars[e - 1].isspace():  # trailing spaces hang past the edge
            e -= 1
        if width and cur and cur_w + sum(adv[a:e]) > width + 0.01:
            lines.append(cur)
            cur, cur_w = [], 0.0
        cur.extend(range(a, b))
        cur_w += sum(adv[a:b])
    lines.append(cur)
    base = [0] + [len(r[0]) for r in runs]
    for k in range(1, len(base)):
        base[k] += base[k - 1]
    out = []
    for line in lines:
        glyphs, pen = [], 0.0
        idx = set(line)
        for ri, sh in enumerate(shaped):
            lo = [ci for ci in range(len(runs[ri][0])) if base[ri] + ci in idx]
            if not lo:
                continue
            dx = pen - sh.x[lo[0]]
            for tf, size, gid, gx, gy, ci in sh.glyphs:
                if base[ri] + ci in idx:
                    glyphs.append((ri, tf, size, gid, gx + dx, gy + runs[ri][6], base[ri] + ci))
            pen += sh.x[lo[-1] + 1] - sh.x[lo[0]]
        out.append(glyphs)
    return out


def _norm(r):
    d = r if isinstance(r, dict) else dict(zip(("text", "size", "weight", "color", "mono", "ls", "shift"), r))
    return (d["text"], d["size"], d.get("weight", 400), d.get("color", "#fff"), d.get("mono", False), d.get("ls", 0.0), d.get("shift", 0.0))


def _note_runs(c, x, y, runs, lines, step, alpha):
    """note() each run of a paragraph: the characters of it that are showing, placed at its first glyph."""
    chars, shown = "".join(r[0] for r in runs), {}
    for li, glyphs in enumerate(lines):
        for ri, tf, size, gid, gx, gy, ci in glyphs:
            a = 1.0 if alpha is None else max(0.0, min(1.0, alpha(ci)))
            if a > 0:
                d = shown.setdefault(ri, [set(), 0.0, x + gx, y + li * step + gy])
                d[0].add(ci)
                d[1] = max(d[1], a)
    for ri, (idx, a, gx, gy) in shown.items():
        s, size, weight, col, mono, ls, _ = runs[ri]
        s = "".join(chars[i] for i in sorted(idx))
        note(c, s, size, weight, mono, ls, a * _alpha(col), gx, gy, measure(s, size, weight, mono, ls))


def rich(c, x, y, runs, width=None, lh=1.5, alpha=None):
    """Mixed-style paragraph; first baseline at y, lines lh * (first run's size) apart.
    runs: (text, size, weight, color, mono, ls, shift) tuples or dicts; shift < 0 raises (superscript).
    alpha: optional f(character index) -> 0..1, e.g. a streaming reveal. Returns the number of lines."""
    runs = tuple(_norm(r) for r in runs)
    lines = _layout(runs, width)
    step = lh * runs[0][1]
    if SEEN is not None:
        _note_runs(c, x, y, runs, lines, step, alpha)
    for li, glyphs in enumerate(lines):
        groups = {}
        for ri, tf, size, gid, gx, gy, ci in glyphs:
            a = 1.0 if alpha is None else round(max(0.0, min(1.0, alpha(ci))), 3)
            if a > 0:
                groups.setdefault((runs[ri][3], a), []).append((tf, size, gid, gx, gy))
        c.save()
        c.translate(x, y + li * step)
        for (col, a), gl in groups.items():
            p = skia.Paint(AntiAlias=True, Color=color(col))
            p.setAlphaf(p.getAlphaf() * a)
            for path in _outline(gl):
                c.drawPath(path, p)
        c.restore()
    return len(lines)
