"""亮色融合风格（Apple 亮色 × Google）的组件：白底和浅灰的格子（bento），很淡的极光色光晕，大而紧的标题从虚到实地升起，
磨砂玻璃的窗口和柔和的投影，iOS 式的分段控件；加上 Google 那边会变形的柔和形状、轻轻一弹的弹簧、胶囊和气泡。

指南（什么时候用、怎么搭、哪些别做）：.claude/skills/motion-film/styles/bright.md。坐标是 1280×720 舞台的设计单位。

    from motion.styles import bright as B

    def frame(c, t):
        B.stage(c)
        B.aurora(c, t)
        B.eyebrow(c, t, 0.4, "功能名", 96, 200)
        B.headline(c, t, 0.5, "标题写一件具体的事", 96, 280)
        ...
        B.end_card(c, t, T.end, "V0.8")
"""
import math
from contextlib import contextmanager
from types import SimpleNamespace

import skia

from .. import gfx
from ..gfx import box, draw_svg, layer, linear_gradient, paint, radial_gradient
from ..icons import icon
from ..text import measure, rich, text
from ..timing import E, P, S, clamp, lerp
from . import LOGO_AR, SITE
from .google import SHAPES, shape, shape_path  # 会变形的形状沿用 Google 的  # noqa: F401

# ---------------------------------------------------------------- tokens
BG, TILE, TILE2 = "#ffffff", "#f5f5f7", "#e8e8ed"  # 底、格子、更深一层（分段控件的轨道）
INK, GRAY, GRAY2, LINE = "#1d1d1f", "#6e6e73", "#86868b", "rgba(0,0,0,.08)"
ACCENT = "#2a7eff"  # 品牌蓝：小标题、用户的气泡、选区、进度
RED, GREEN = "#ff3b30", "#34c759"  # 要减掉的东西、完成
TONAL = SimpleNamespace(blue="#dbe7ff", cyan="#d2f3fa", yellow="#fff0b8", violet="#ebe3ff")  # 色调格子和形状，一画面一块
AURORA = [("rgba(42,126,255,.13)", 0.0), ("rgba(0,182,217,.11)", 1.7), ("rgba(139,92,246,.09)", 3.1),
          ("rgba(255,170,110,.08)", 4.4)]  # 很淡的极光：几团光在白底上缓慢漂，画面大部分还是白的
GRADIENT = ("#2a7eff", "#00b6d9")  # 渐变字：全片只给版本号
TYPE = SimpleNamespace(hero=140, title=60, body=28, label=18)
UI = SimpleNamespace(xs=12, sm=14, base=16, lg=20)
EASE = SimpleNamespace(enter=E.outExpo, move=E.inOutCubic, exit=E.inCubic, drift=E.inOutSine)
SPRING = SimpleNamespace(soft=(300, 28), fast=(600, 40))  # 阻尼比约 0.81、0.82：到位时轻轻一弹
SHADOW = [(0, 24, 60, -18, "rgba(0,0,0,.14)"), (0, 2, 6, 0, "rgba(0,0,0,.04)")]


# ---------------------------------------------------------------- the room
def stage(c):
    c.clear(gfx.color(BG))


def aurora(c, t, alpha=1.0, spots=((300, 180, 640), (1000, 160, 600), (860, 560, 620), (240, 600, 560))):
    """很淡的极光：几团柔和的彩色光在白底上缓慢漂移（每团走自己的轨迹）。光只在背景，不压内容。"""
    if alpha <= 0:
        return
    with layer(c, alpha=alpha):
        for (cx, cy, r), (col, ph) in zip(spots, AURORA):
            x = cx + 90 * math.sin(t * 0.21 + ph)
            y = cy + 50 * math.cos(t * 0.17 + 1.3 * ph)
            p = paint(shader=radial_gradient(x, y, r, 0.8 * r, [(col, 0), ("transparent", 1)]))
            p.setDither(True)  # 很淡的渐变在 8 位色深下会出一圈圈色阶，抖动把它打散
            c.drawPaint(p)


def logo(c, x, y, h, alpha=1.0):
    draw_svg(c, "logo.svg", x, y, h * LOGO_AR, h, alpha=alpha)


# ---------------------------------------------------------------- motion
def rise(t, t0, d=0.9, dist=28):
    """Apple 式的入场：(透明度, 位移, 模糊)。从下方 dist 处、带一点模糊，减速升到位、变清楚。"""
    p = P(t, t0, d, EASE.enter)
    return clamp(P(t, t0, 0.6 * d)), (1 - p) * dist, (1 - p) * 8


def pop(t, t0, spring=None):
    """轻弹的进场比例 0→1（会略冲过 1）：形状、胶囊、气泡、格子出现时用它缩放。"""
    return max(0.0, S(t, t0, *(spring or SPRING.soft)))


@contextmanager
def popped(c, t, t0, cx, cy, spring=None):
    """以 (cx, cy) 为中心按 pop() 缩放，同时淡入。"""
    k = pop(t, t0, spring)
    with layer(c, alpha=clamp(P(t, t0, 0.2))):
        c.translate(cx, cy)
        c.scale(k, k)
        c.translate(-cx, -cy)
        yield k


@contextmanager
def leaving(c, t, out):
    """退场：淡出、稍微缩小、带一点模糊（0.35 s 左右，inCubic）。"""
    p = P(t, *out, EASE.exit)
    with layer(c, alpha=1 - p, blur=6 * p, bounds=(-200, -200, 1480, 920) if p > 0.01 else None):
        c.translate(640, 360)
        c.scale(1 - 0.03 * p, 1 - 0.03 * p)
        c.translate(-640, -360)
        yield


@contextmanager
def push(c, t, t0, d, amount=0.03, cx=640, cy=360):
    """停留时缓慢推近：从 1 推到 1 + amount（inOutSine）。读字时画面几乎不动，但不僵。"""
    k = 1 + amount * P(t, t0, d, EASE.drift)
    c.save()
    c.translate(cx, cy)
    c.scale(k, k)
    c.translate(-cx, -cy)
    try:
        yield
    finally:
        c.restore()


# ---------------------------------------------------------------- type
def headline(c, t, t0, s, x, y, size=None, color=INK, align="left", grad=None, weight=600):
    """大标题：整行从虚到实地升起。字距收紧（−2%）。grad=(色, 色) 时字面是横向渐变，只给版本号用。"""
    size = size or TYPE.title
    a, dy, blur = rise(t, t0)
    if a <= 0:
        return
    ls = -0.02 * size
    w = measure(s, size, weight, ls=ls)
    x0 = x - {"left": 0, "center": w / 2, "right": w}[align]
    with layer(c, alpha=a, blur=blur, bounds=(x0 - 40, y - 1.3 * size, x0 + w + 40, y + 0.6 * size + dy)):
        p = paint(shader=linear_gradient(x0, y - size, w, size, 90, [(grad[0], 0), (grad[1], 1)])) if grad else None
        text(c, x0, y + dy, s, size, weight, color, ls=ls, paint=p)


def eyebrow(c, t, t0, s, x, y, color=ACCENT, align="left"):
    """标题上方的小标题：功能名，品牌蓝，label 档。"""
    a, dy, _ = rise(t, t0, 0.7, 16)
    if a > 0:
        with layer(c, alpha=a):
            text(c, x, y + dy, s, TYPE.label, 600, color, align=align)


def line(c, t, t0, s, x, y, color=GRAY, align="left", size=None):
    """一行说明：灰色，body 档。"""
    a, dy, _ = rise(t, t0, 0.8, 18)
    if a > 0:
        with layer(c, alpha=a):
            text(c, x, y + dy, s, size or TYPE.body, 400, color, align=align)


# ---------------------------------------------------------------- surfaces
def tile(c, x, y, w, h, color=TILE, r=32, shadow=False):
    """格子（bento）：浅灰或色调，大圆角；放在白底上不用阴影，浮在内容上时 shadow=True。"""
    if shadow:
        for s in SHADOW:
            box(c, x, y, w, h, r, shadow=s)
    box(c, x, y, w, h, r, bg=color)


@contextmanager
def tile_in(c, t, t0, x, y, w, h, color=TILE, r=32, shadow=False):
    """格子进场：淡入、从下方 24 升起、从 0.96 轻弹到 1；格子画好后在 with 里画内容（舞台坐标）。
    还没进场时整组透明，with 里的内容也看不见；返回值说明格子是否已经出现。"""
    k = pop(t, t0)
    a = clamp(P(t, t0, 0.35))
    s = 0.96 + 0.04 * k
    with layer(c, alpha=a):
        c.translate(x + w / 2, y + h / 2 + (1 - clamp(k)) * 24)
        c.scale(s, s)
        c.translate(-(x + w / 2), -(y + h / 2))
        tile(c, x, y, w, h, color, r, shadow)
        yield a > 0


def glass(c, x, y, w, h, r=28):
    """亮色的磨砂玻璃面板：白色 78% 的底、极细的描边、两层柔和投影。窗口、浮在画面上的界面用它。"""
    for s in SHADOW:
        box(c, x, y, w, h, r, shadow=s)
    box(c, x, y, w, h, r, bg="rgba(255,255,255,.78)", border=(1, "rgba(0,0,0,.06)"))


def chip(c, x, y, s, icon_name=None, color=TILE, ink=INK, size=None, icon_color=ACCENT):
    """胶囊：浅灰底，可带一个图标（比如完成的对勾）。返回宽度。"""
    size = size or UI.sm
    h = 2.2 * size
    iw = 1.3 * size if icon_name else 0
    w = measure(s, size, 500) + 1.6 * size + iw
    box(c, x, y, w, h, h / 2, bg=color)
    if icon_name:
        icon(c, icon_name, x + 0.7 * size, y + h / 2 - 0.5 * size, size, icon_color)
    text(c, x + 0.8 * size + iw, y + h / 2 + 0.36 * size, s, size, 500, ink)
    return w


def bubble(c, x, y, runs, color=ACCENT, ink="#ffffff", size=None, side="right"):
    """聊天气泡：用户的话用品牌蓝、靠右；Agent 的话用浅灰、靠左。runs 是一句话，或 rich() 的几段。返回 (宽, 高)。"""
    size = size or UI.base
    runs = [(runs, size, 400, ink)] if isinstance(runs, str) else runs
    w = sum(measure(r[0], r[1], r[2] if len(r) > 2 else 400) for r in runs) + 1.6 * size
    h = 2.3 * size
    rr = 0.5 * h
    box(c, x, y, w, h, (rr, rr, 0.25 * rr, rr) if side == "right" else (rr, rr, rr, 0.25 * rr), bg=color)
    rich(c, x + 0.8 * size, y + h / 2 + 0.36 * size, runs)
    return w, h


def avatar(c, cx, cy, r, icon_name="spark"):
    """圆形头像：品牌蓝到青的渐变，中间一个白色图标（Agent、功能的标识）。"""
    c.drawCircle(cx, cy, r, paint(shader=linear_gradient(cx - r, cy - r, 2 * r, 2 * r, 135, [(GRADIENT[0], 0), (GRADIENT[1], 1)])))
    icon(c, icon_name, cx - 0.55 * r, cy - 0.55 * r, 1.1 * r, "#ffffff")


def segmented(c, x, y, items, pos, size=None):
    """iOS 式分段控件：浅灰轨道，白色的滑块带柔和投影，pos 是滑块所在的序号，可以是小数（滑动中）。返回总宽。"""
    size = size or UI.base
    h, pad = 2.25 * size, 1.2 * size
    ws = [measure(s, size, 600) + 2 * pad for s in items]
    xs = [x + 3 + sum(ws[:i]) for i in range(len(items))]
    total = sum(ws) + 6
    box(c, x, y, total, h, h / 2, bg=TILE2)
    i0 = max(0, min(len(items) - 1, int(math.floor(pos))))
    i1 = min(len(items) - 1, i0 + 1)
    f = pos - i0
    sx, sw = lerp(xs[i0], xs[i1], f), lerp(ws[i0], ws[i1], f)
    box(c, sx, y + 3, sw, h - 6, (h - 6) / 2, bg="#ffffff", shadow=(0, 2, 6, 0, "rgba(0,0,0,.12)"))
    for i, (s, w, sx_) in enumerate(zip(items, ws, xs)):
        on = clamp(1 - abs(pos - i))
        col = INK if on > 0.5 else GRAY
        text(c, sx_ + w / 2, y + h / 2 + 0.36 * size, s, size, 600, col, align="center")
    return total


# ---------------------------------------------------------------- end card
def end_card(c, t, t0, version, site=SITE):
    """片尾：极光、两三个柔和的形状慢慢转，字标、渐变字面的版本号、官网依次升起，缓慢推近，停到最后一帧。"""
    if (a := P(t, t0, 0.5)) <= 0:
        return
    with layer(c, alpha=a):
        aurora(c, t)
        s = t - t0
        shape(c, 905, 520, 64 * pop(t, t0 + 0.2), "cookie9", TONAL.yellow, rot=-s * 12)
        shape(c, 375, 210, 44 * pop(t, t0 + 0.3), "clover", TONAL.cyan, rot=s * 16)
        shape(c, 1010, 190, 30 * pop(t, t0 + 0.4), "squircle", TONAL.violet, rot=s * 20)
        with push(c, t, t0 + 0.4, 3.0, 0.025):
            la, dy, blur = rise(t, t0 + 0.1)
            if la > 0:
                with layer(c, alpha=la, blur=blur, bounds=(500, 160, 780, 300)):
                    logo(c, 640 - 22 * LOGO_AR, 214 + dy, 44)
            headline(c, t, t0 + 0.25, version, 640, 420, TYPE.hero, align="center", grad=GRADIENT)
            line(c, t, t0 + 0.6, site, 640, 486, GRAY, align="center")
