"""Google 风格（参考 Material 3 Expressive）的组件：浅色的色调表面，大圆角和会变形的形状，有弹性的空间运动，
饱满的品牌色块，逐字弹起的大标题。

指南（什么时候用、怎么搭、哪些别做）：.claude/skills/motion-film/styles/google.md。坐标是 1280×720 舞台的设计单位。

    from motion.styles import google as G

    def frame(c, t):
        G.surface(c)
        G.shape(c, 1010, 330, 230 * G.pop(t, 0.3), "circle", G.PRIMARY_CONTAINER, rot=t * 10, to="cookie9", p=...)
        G.headline(c, t, 0.5, "一句话说一件事", 96, 300)
        ...
        G.end_card(c, t, T.end, "V0.8")
"""
import math
from types import SimpleNamespace

import skia

from .. import gfx
from ..gfx import box, draw_svg, layer, paint
from ..text import measure, text
from ..timing import E, P, S, clamp, lerp
from . import LOGO_AR, SITE

# ---------------------------------------------------------------- tokens：以 SXO 品牌蓝为种子的浅色方案
SURFACE, SURFACE_LOW, SURFACE_HIGH = "#f8f9ff", "#eef1f8", "#e2e6ef"
ON, ON_VAR, OUTLINE = "#191c20", "#44474e", "#c4c6d0"
PRIMARY, ON_PRIMARY, PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER = "#2a7eff", "#ffffff", "#d6e3ff", "#001b3e"
SECONDARY, SECONDARY_CONTAINER, ON_SECONDARY_CONTAINER = "#0097b2", "#bfeefa", "#00363f"
TERTIARY, TERTIARY_CONTAINER, ON_TERTIARY_CONTAINER = "#b58f00", "#ffe68a", "#3b2f00"
ERROR, ERROR_CONTAINER = "#ba1a1a", "#ffdad6"  # 要减掉、出错的东西
TYPE = SimpleNamespace(display=112, headline=56, title=32, label=22)
SPRING = SimpleNamespace(spatial=(380, 24), fast=(700, 40), effect=(900, 60))  # 阻尼比约 0.62 / 0.76 / 1.0
SHAPES = ("circle", "squircle", "cookie4", "cookie6", "cookie9", "cookie12", "clover", "flower", "blob")


# ---------------------------------------------------------------- shapes that morph
def _radius(kind, a):
    """Polar radius of a shape at angle a (radians), for a unit size. Shapes morph by mixing these."""
    if kind == "circle":
        return 1.0
    if kind == "squircle":
        return 0.9 * (abs(math.cos(a)) ** 4 + abs(math.sin(a)) ** 4) ** -0.25
    if kind.startswith("cookie"):
        n = int(kind[6:] or 9)
        return 1 + (0.45 / n) * math.cos(n * a)
    if kind == "clover":
        return 0.74 + 0.26 * math.cos(2 * a) ** 2
    if kind == "flower":
        return 1 + 0.09 * math.cos(8 * a)
    if kind == "blob":
        return 1 + 0.08 * math.cos(2 * a) + 0.06 * math.cos(3 * a + 1.1)
    raise ValueError(f"shape {kind!r}: one of {', '.join(SHAPES)}")


def shape_path(cx, cy, r, kind="circle", rot=0.0, to=None, p=0.0, n=240):
    """Path of a shape of radius r at (cx, cy), turned rot degrees; with `to`, morphed p (0..1) of the way there."""
    path, rr = skia.Path(), math.radians(rot)
    for i in range(n):
        a = 2 * math.pi * i / n
        k = _radius(kind, a) if to is None or p <= 0 else lerp(_radius(kind, a), _radius(to, a), clamp(p))
        x, y = cx + r * k * math.cos(a + rr), cy + r * k * math.sin(a + rr)
        (path.lineTo if i else path.moveTo)(x, y)
    path.close()
    return path


def shape(c, cx, cy, r, kind, color, rot=0.0, to=None, p=0.0, alpha=1.0):
    """一个实心的形状（SHAPES 里的一种），可以在两种形状之间变形。形状是装饰也是容器：数字、图标可以放在上面。"""
    if r > 0.5:
        c.drawPath(shape_path(cx, cy, r, kind, rot, to, p), paint(color, alpha=alpha))


def pop(t, t0, spring=None):
    """弹簧进场的比例 0→1，会冲过 1 再回来：形状、卡片、图标出现时用它缩放。"""
    return max(0.0, S(t, t0, *(spring or SPRING.spatial)))


# ---------------------------------------------------------------- surfaces
def surface(c, color=SURFACE):
    c.clear(gfx.color(color))


def container(c, x, y, w, h, color=SURFACE_HIGH, r=36, alpha=1.0):
    """色调容器：大圆角、纯色、没有描边和阴影，层次靠颜色深浅。"""
    box(c, x, y, w, h, r, bg=color, alpha=alpha)


def grow(c, t, t0, x, y, w, h, color, r=36, origin=None, spring=None):
    """容器从一个圆长成圆角矩形：位置、大小、圆角一起走弹簧，到位时轻轻回弹。origin=(cx, cy, 直径)，默认从中心的
    小圆开始。返回进度（会略超过 1），里面的内容在它接近 1 时再出现。"""
    k = pop(t, t0, spring)
    if k <= 0:
        return 0.0
    ox, oy, od = origin or (x + w / 2, y + h / 2, min(w, h) * 0.3)
    cw, ch = max(1.0, lerp(od, w, k)), max(1.0, lerp(od, h, k))
    cx, cy = lerp(ox, x + w / 2, k), lerp(oy, y + h / 2, k)
    box(c, cx - cw / 2, cy - ch / 2, cw, ch, lerp(od / 2, r, min(1.0, k)), bg=color)
    return k


def chip(c, x, y, s, color=SECONDARY_CONTAINER, ink=ON_SECONDARY_CONTAINER, size=None):
    """胶囊标签。返回宽度。"""
    size = size or TYPE.label
    h = 1.9 * size
    w = measure(s, size, 500) + 1.4 * size
    box(c, x, y, w, h, h / 2, bg=color)
    text(c, x + 0.7 * size, y + h / 2 + 0.36 * size, s, size, 500, ink)
    return w


def bubble(c, x, y, runs, color=PRIMARY, ink=ON_PRIMARY, size=None, side="right"):
    """聊天气泡：大圆角，说话人那一侧的下角收小。runs 是一句话，或者 rich() 的几段（上标之类）。(x, y) 是左上角；
    返回 (宽, 高)。用户的话用主色、靠右；Agent 的话用第二色容器、靠左。"""
    from ..text import rich
    size = size or TYPE.title
    runs = [(runs, size, 400, ink)] if isinstance(runs, str) else runs
    w = sum(measure(r[0], r[1], r[2] if len(r) > 2 else 400) for r in runs) + 1.6 * size
    h = 2.1 * size
    r = h / 2
    box(c, x, y, w, h, (r, r, 0.3 * r, r) if side == "right" else (r, r, r, 0.3 * r), bg=color)
    rich(c, x + 0.8 * size, y + h / 2 + 0.36 * size, runs)
    return w, h


def segmented(c, x, y, items, on, size=None, k=1.0):
    """分段按钮（Material 的 segmented button）：一整条全圆角的描边，选中的那段填第二色容器、前面一个对勾。
    on：选中的序号；k：选中段的弹簧进度（0..1，换选中项时从 0 弹到 1）。返回总宽。"""
    from ..icons import icon
    size = size or TYPE.label
    h, pad = 2.0 * size, 1.1 * size
    ws = [measure(s, size, 500) + 2 * pad + (1.1 * size if i == on else 0) for i, s in enumerate(items)]
    total = sum(ws)
    box(c, x, y, total, h, h / 2, border=(1.5, OUTLINE))
    sx = x
    for i, (sw, label) in enumerate(zip(ws, items)):
        if i:
            c.drawRect(skia.Rect.MakeXYWH(sx, y, 1.5, h), paint(OUTLINE))
        if i == on and k > 0:
            left, right = (h / 2 if i == 0 else 0), (h / 2 if i == len(items) - 1 else 0)
            with layer(c, alpha=clamp(k)):
                box(c, sx + 1.5, y + 1.5, sw - 3, h - 3, (left, right, right, left), bg=SECONDARY_CONTAINER)
                icon(c, "check", sx + pad - 0.1 * size, y + h / 2 - 0.45 * size, 0.9 * size, ON_SECONDARY_CONTAINER)
        tx = sx + pad + (1.1 * size if i == on else 0)
        text(c, tx, y + h / 2 + 0.36 * size, label, size, 500, ON_SECONDARY_CONTAINER if i == on else ON_VAR)
        sx += sw
    return total


def logo(c, x, y, h, alpha=1.0):
    draw_svg(c, "logo.svg", x, y, h * LOGO_AR, h, alpha=alpha)


# ---------------------------------------------------------------- type
def headline(c, t, t0, s, x, y, size=None, color=ON, weight=600, stagger=0.045, align="left", spring=None):
    """一行大字逐字（英文逐词）弹上来：每个单位一个弹簧，错开 stagger 秒，从下方 0.5 个字高的位置升到基线。"""
    size = size or TYPE.headline
    units, i = [], 0
    while i < len(s):  # CJK one character at a time, latin words whole
        j = i + 1
        while j < len(s) and s[j].isascii() and s[j - 1].isascii() and not s[j].isspace() and not s[j - 1].isspace():
            j += 1
        units.append((i, s[i:j]))
        i = j
    x0 = x - {"left": 0, "center": measure(s, size, weight) / 2, "right": measure(s, size, weight)}[align]
    for n, (i, u) in enumerate(units):
        if not u.strip():
            continue
        k = pop(t, t0 + n * stagger, spring)
        if k <= 0:
            continue
        with layer(c, alpha=clamp(P(t, t0 + n * stagger, 0.18))):
            text(c, x0 + measure(s[:i], size, weight), y + (1 - k) * 0.5 * size, u, size, weight, color)


def end_card(c, t, t0, version, site=SITE):
    """片尾：一个色块从圆长出来、慢慢转着变成饼干形；前面是字标、版本号和官网，各自弹上来，停到最后一帧。"""
    k = pop(t, t0)
    if k <= 0:
        return
    shape(c, 640, 330, 236 * k, "circle", PRIMARY_CONTAINER, rot=(t - t0) * 9, to="cookie12", p=P(t, t0 + 0.2, 1.0, E.inOutCubic))
    shape(c, 905, 520, 64 * pop(t, t0 + 0.25), "clover", TERTIARY_CONTAINER, rot=-(t - t0) * 14)
    shape(c, 380, 170, 40 * pop(t, t0 + 0.32), "squircle", SECONDARY_CONTAINER, rot=(t - t0) * 18)
    if (a := P(t, t0 + 0.15, 0.3)) > 0:
        lk = pop(t, t0 + 0.15, SPRING.fast)
        with layer(c, alpha=a):
            c.translate(640, 236)
            c.scale(lk, lk)
            logo(c, -20 * LOGO_AR, -20, 40)
    headline(c, t, t0 + 0.3, version, 640, 382, TYPE.display, ON_PRIMARY_CONTAINER, align="center", stagger=0.06)
    if (sa := P(t, t0 + 0.8, 0.4)) > 0:
        w = measure(site, TYPE.label, 500) + 1.4 * TYPE.label
        with layer(c, alpha=sa):
            c.translate(0, (1 - pop(t, t0 + 0.8, SPRING.fast)) * 12)
            chip(c, 640 - w / 2, 430, site, SURFACE, ON_PRIMARY_CONTAINER)
