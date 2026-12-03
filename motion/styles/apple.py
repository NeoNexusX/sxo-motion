"""Apple 风格的组件：暗场，光从内容里来，深色玻璃卡片，景深，缓慢不停的镜头，遮罩里滚动的标题，渐变字面的大版本号。

指南（什么时候用、怎么搭、哪些别做）：.claude/skills/motion-film/styles/apple.md。组件来自 V0.8 版本公告开头
（scenes/v08-opener.py），参数化以后给每支 Apple 风格的片子用。坐标是 1280×720 舞台的设计单位。

    from motion.styles import apple as A

    def frame(c, t):
        A.stage(c)
        A.glows(c, "center")
        ...                      # 卡片、倾斜的界面、标题
        A.end_card(c, t, T.end, "V0.8", until=DURATION)
        A.grain(c, t)
        A.vignette(c)
"""
from types import SimpleNamespace

import skia

from .. import gfx
from ..gfx import (box, conic_gradient, css3d, draw_image, draw_svg, image, layer, linear_gradient, noise_tile, once, paint,
                   radial_gradient, raster, rrect)
from ..text import measure, text
from ..timing import E, P, hash01, lerp, typed
from . import LOGO_AR, SITE

# ---------------------------------------------------------------- tokens
BG, FG, MUTED, LINE = "#040507", "#f4f4f5", "#a1a1aa", "rgba(255,255,255,.09)"
ACCENT, KICKER, SELECT, ALERT, OK = "#7fb0ff", "#a9c4ff", "#6ea8ff", "#ff5c8a", "#10b981"
TYPE = SimpleNamespace(hero=172, title=44, sub=24, small=16)  # 片子自己说的话：版本号、标题、小标题、标签
UI = SimpleNamespace(xs=12, sm=14, base=16, lg=20)  # 重画的界面里的字：和前端的 Tailwind 字号一致
EASE = SimpleNamespace(enter=E.outCubic, emphasis=E.outExpo, morph=E.m3Std, handoff=E.inOutCubic, drift=E.inOutSine,
                       exit=E.inCubic)
POP, SETTLE = (300, 18), (260, 26)  # S(t, t0, *POP)：徽章明显弹一下；S(t, t0, *SETTLE)：卡片轻轻落定
CHASE = [("rgba(59,130,246,0)", 0), ("#3b82f6", 70), ("#22d3ee", 120), ("#a78bfa", 170), ("rgba(167,139,250,0)", 230),
         ("rgba(59,130,246,0)", 360)]
HALO = [("transparent", 0), ("rgba(59,130,246,.55)", 70), ("rgba(34,211,238,.45)", 120), ("rgba(167,139,250,.45)", 170),
        ("transparent", 230), ("transparent", 360)]
BAR = [("#22d3ee",), ("#3b82f6",)]  # 进度和数值：青到蓝
GLOWS = {  # 两层大径向光：(cx, cy, rx, ry, 颜色, 消失处)。蓝为主、紫为辅
    "center": [(896, 288, 448, 252, "rgba(124,58,237,.14)", 0.7), (640, 374.4, 640, 324, "rgba(37,99,235,.32)", 0.72)],
    "left": [(1024, 201.6, 512, 324, "rgba(124,58,237,.18)", 0.7), (409.6, 417.6, 704, 396, "rgba(37,99,235,.30)", 0.7)],
}


# ---------------------------------------------------------------- the room
def stage(c):
    c.clear(gfx.color(BG))


def glows(c, layout="center", alpha=1.0):
    """两层大径向光，每个进程只栅格化一次。layout："center"、"left"，或者自己的 GLOWS 那样的列表。"""
    if alpha <= 0:
        return
    spec = GLOWS[layout] if isinstance(layout, str) else layout

    def draw(cv):
        for cx, cy, rx, ry, col, stop in spec:
            cv.drawPaint(paint(shader=radial_gradient(cx, cy, rx, ry, [(col, 0), ("transparent", stop)])))
    draw_image(c, once(("apple.glows", str(spec)), 1280, 720, draw), 0, 0, 1280, 720, alpha=alpha)


def data_light(c, src, alpha, w=1500, cx=640, cy=360, rot=-8, blur=26, sat=1.2):
    """把数据图放大、转一点、高斯模糊、加饱和，当作背景里失焦的光：数据本身就是光源。src 是 assets/ 下的文件名
    或一张 skia.Image（比如 motion.data 加工好的图）。"""
    if alpha <= 0:
        return

    def draw(cv):
        img = image(src) if isinstance(src, str) else src
        h = w * img.height() / img.width()
        with layer(cv, blur=blur, saturate=sat):
            cv.translate(cx, cy)
            cv.rotate(rot)
            draw_image(cv, img, -w / 2, -h / 2, w, h)
    key = src if isinstance(src, str) else id(src)
    draw_image(c, once(("apple.light", key, w, cx, cy, rot, blur, sat), 1280, 720, draw), 0, 0, 1280, 720, alpha=alpha)


def grain(c, t, alpha=0.09):
    """活的胶片颗粒：每秒换 24 次偏移，叠加混合。GIF 时间轴里给 0：256 色下会变成满屏噪点。"""
    if alpha <= 0:
        return
    g = int(t * 24)
    m = skia.Matrix.MakeAll(1 / gfx.DPR, 0, hash01(g) * 220, 0, 1 / gfx.DPR, hash01(g + 7) * 220, 0, 0, 1)
    sh = noise_tile(scale=gfx.DPR).makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat, gfx.NEAREST, m)
    c.drawPaint(paint(shader=sh, alpha=alpha, blend=skia.BlendMode.kOverlay))


def vignette(c, strength=0.7):
    v = once(("apple.vignette", strength), 1280, 720, lambda cv: cv.drawPaint(paint(
        shader=radial_gradient(640, 360, 1536, 648, [("transparent", 0.55), (f"rgba(0,0,0,{strength})", 1)]))))
    draw_image(c, v, 0, 0, 1280, 720)


def logo(c, x, y, h, alpha=1.0):
    draw_svg(c, "logo-dark.svg", x, y, h * LOGO_AR, h, alpha=alpha)


# ---------------------------------------------------------------- surfaces
def glass(c, w, h, r, t, chase=True):
    """深色玻璃卡片，画在 (0, 0) 起的 w×h：渐变的底、柔和的投影；chase 时边外 1.5 宽的锥形流光沿边转动（每秒 150°）。
    一个画面里最多一张卡片带流光：它就是焦点。"""
    box(c, 0, 0, w, h, r, shader=linear_gradient(0, 0, w, h, 180, [("rgba(26,27,33,.94)", 0), ("rgba(14,15,19,.94)", 1)]),
        shadow=(0, 30, 80, -20, "rgba(0,0,0,.8)"))
    if chase:
        ring = skia.Path()
        ring.addRRect(rrect(-1.5, -1.5, w + 3, h + 3, r))
        ring.addRRect(rrect(0, 0, w, h, max(0, r - 1.5)))
        ring.setFillType(skia.PathFillType.kEvenOdd)
        c.drawPath(ring, paint(shader=conic_gradient(w / 2, h / 2, 210 + t * 150, CHASE)))
    else:
        box(c, 0, 0, w, h, r, border=(1, "rgba(255,255,255,.1)"))


def halo(c, x, y, w, h, t, alpha, blur=40):
    """卡片背后模糊的锥形光晕，和流光同一组颜色、同一个角度。卡片在 (x, y, w, h)，在卡片之前画。"""
    if alpha <= 0.002:
        return
    hw, hh = w + 60, h + 60

    def draw(cv):
        with layer(cv, blur=blur):
            cv.drawRRect(rrect(0, 0, hw, hh, 60), paint(shader=conic_gradient(hw / 2, hh / 2, 210 + t * 150, HALO)))
    with gfx.readable(0):
        img = raster(hw, hh, draw, gfx.DPR * 0.5, pad=120)
    draw_image(c, img, x - 150, y - 150, hw + 240, hh + 240, alpha=alpha)


def card(c, t, x, y, w, h, draw, t_in, t_out=None, r=20, chase=True):
    """浮起的玻璃卡片：t_in 起由虚变实、从下方 24 升到位（0.55 s，outExpo）；t_out 起向左滑开、变虚、淡出（0.45 s）。
    draw(c) 在卡片自己的 w×h 坐标里画内容。"""
    a_in = P(t, t_in, 0.55, EASE.emphasis)
    a_out = P(t, t_out, 0.45, EASE.handoff) if t_out is not None else 0.0
    if (alpha := P(t, t_in, 0.25) * (1 - a_out)) <= 0.002:
        return
    blur = (1 - a_in) * 10 + a_out * 12
    with layer(c, alpha=alpha, blur=blur, bounds=(x - 140, y - 120, x + w + 140, y + h + 160)), gfx.readable(1 if blur < 1.5 else 0):
        c.translate(x - 50 * a_out, y + (1 - a_in) * 24)
        glass(c, w, h, r, t, chase)
        draw(c)


def bar(c, x, y, w, frac, h=8, colors=BAR, glow=True, track="rgba(255,255,255,.08)"):
    """进度或数值条：暗轨道上一条青到蓝的渐变，带一点同色的光。"""
    box(c, x, y, w, h, h / 2, bg=track)
    if (fw := w * max(0.0, min(1.0, frac))) > 0.5:
        box(c, x, y, fw, h, h / 2, shader=linear_gradient(x, 0, fw, 1, 90, colors),
            shadow=(0, 0, 14, 0, "rgba(59,130,246,.55)") if glow else None)


# ---------------------------------------------------------------- camera and depth
def _soft(c, img, blur, brightness, w, h):
    with layer(c, blur=blur, brightness=brightness):
        draw_image(c, img, 0, 0, w, h)


def plane(c, draw, w, h, x, y, fns, *, origin=(0.5, 0.4), alpha=1.0, focus=1.0, recede=0.0, sweep=None, radius=26,
          focus_at=(0.46, 0.52), focus_r=(0.48, 0.52)):
    """倾斜的界面平面加景深。draw(cv) 在平面自己的 w×h 坐标里画界面；平面左上角在舞台的 (x, y)，fns 是 css3d 的变换
    （perspective、rotateX、rotateZ、translate、scale），以平面上的 origin 处为原点。
    后面一份整幅模糊（景深外），前面一份清晰的只在焦点椭圆里露出：focus 0..1 是焦点出来的程度（0 整幅都虚）。
    recede 0..1：整幅变虚、离场。sweep 0..1：一道扫光从右扫到左，一个镜头最多一次；None 就没有。"""
    if alpha <= 0.002:
        return
    br = 14 * recede
    blur = (lerp(10, 7, focus) ** 2 + br ** 2) ** 0.5
    sharp = focus > 0.002
    lo, hi = gfx.DPR * 0.5, gfx.DPR * 4 / 3  # px per unit: blurred copies / the sharp copy (extra for the near edge)
    k = hi if sharp and br < 2 else lo
    surf = skia.Surface(max(1, int(w * k)), max(1, int(h * k)))
    cv = surf.getCanvas()
    cv.scale(k, k)
    with gfx.offscreen(k), gfx.readable(alpha * focus * (1 - recede)):
        draw(cv)
    flat = surf.makeImageSnapshot()
    spad = 3 * br
    if sharp:  # the sharp copy only shows inside the focus ellipse: bake that mask into its texture
        cv.drawRect(skia.Rect.MakeWH(w, h), paint(shader=radial_gradient(focus_at[0] * w, focus_at[1] * h, focus_r[0] * w,
                                                                        focus_r[1] * h, [("#000", 0.45), ("transparent", 0.85)]),
                                                  blend=skia.BlendMode.kDstIn))
        focused = surf.makeImageSnapshot()
        if br > 0.01:
            focused = raster(w, h, lambda cv_: _soft(cv_, focused, br, 1, w, h), k, spad)
    pad = 3 * blur
    soft = raster(w, h, lambda cv_: _soft(cv_, flat, blur, lerp(0.55, 0.8, focus), w, h), lo, pad)
    c.save()
    c.concat(css3d(x + origin[0] * w, y + origin[1] * h, *fns))
    c.translate(x, y)
    with layer(c, alpha=alpha):
        draw_image(c, soft, -pad, -pad, w + 2 * pad, h + 2 * pad)
        if sharp:
            draw_image(c, focused, -spad, -spad, w + 2 * spad, h + 2 * spad, alpha=focus)
        if sweep is not None and 0 < sweep < 1:  # one light sweep, screen-blended
            bx = -2 * w * lerp(1.10, -0.10, sweep)
            g = linear_gradient(bx, 0, 3 * w, h, 105, [("transparent", 0.38), ("rgba(255,255,255,.10)", 0.47),
                                                       ("rgba(255,255,255,.03)", 0.52), ("transparent", 0.60)])
            c.drawRRect(rrect(0, 0, w, h, radius), paint(shader=g, blend=skia.BlendMode.kScreen))
    c.restore()


def glow(c, draw, bounds, sigma=7, res=0.5):
    """SVG 式的辉光：draw(cv) 画的线条先在低分辨率下模糊、叠两遍，再画一遍清晰的。bounds=(左, 上, 右, 下) 要留出
    模糊的余量。在缩放过的坐标里用时，res 乘上那个缩放（辉光的分辨率跟着画面走）。"""
    x0, y0, x1, y1 = bounds

    def soft(cv):
        cv.translate(-x0, -y0)
        with layer(cv, blur=sigma):
            draw(cv)
    with gfx.readable(0):
        img = raster(x1 - x0, y1 - y0, soft, gfx.DPR * res)
    for _ in range(2):
        draw_image(c, img, x0, y0, x1 - x0, y1 - y0)
    draw(c)


# ---------------------------------------------------------------- type
def captions(c, t, items, x=70, top=60, roll=0.45, fade_in=0.45, lift=0.45):
    """左上角的标题，按时间先后：items = [(小标题, 标题, 进场, 离场), ...]，小标题可以是 ""。
    第一个在遮罩里从下面升起；后面的进场时和前一个一起滚动：旧的向上滚出，新的从下面滚进，两行始终隔着一点；
    最后一个在离场时刻上移、淡出。小标题 TYPE.sub、浅蓝；标题 TYPE.title、白。"""
    ks, ts = TYPE.sub, TYPE.title
    ky, ty = top + ks, top + ks + 16 + ts
    swap = lambda t0: P(t, t0 - 0.05, roll, EASE.emphasis)
    for i, (kicker, title, t_in, t_out) in enumerate(items):
        nxt = items[i + 1][2] if i + 1 < len(items) else None
        r = swap(nxt) if nxt is not None else 0.0
        if r >= 1:
            continue
        out = 0.0 if nxt is not None else P(t, t_out, lift, EASE.exit)
        if (alpha := P(t, t_in - 0.05, fade_in) * (1 - out)) <= 0:
            continue
        come = (1 - swap(t_in)) if i else (1 - P(t, t_in, roll, EASE.emphasis))
        with layer(c, alpha=alpha):
            c.translate(0, -12 * out)
            for s, size, y, col, ls in ((kicker, ks, ky, KICKER, 0.2), (title, ts, ty, FG, -0.4)):
                if s:
                    c.save()
                    c.clipRect(skia.Rect.MakeXYWH(x - 2, y - 1.05 * size, measure(s, size, 600, ls=ls) + 6, 1.35 * size))
                    text(c, x, y + (come - r) * 1.45 * size, s, size, 600, col, ls=ls)
                    c.restore()


def typewriter(c, x, y, s, t, t0, per_char, size, color=FG, cursor="#60a5fa", weight=400):
    """打字机：s 的前 (t − t0) / per_char 个字；光标打字时常亮，打完以后闪烁。返回打完的时刻。"""
    done = t0 + per_char * len(s)
    w = text(c, x, y, typed(s, (t - t0) / per_char), size, weight, color)
    blink = 1 if t0 <= t <= done else (0.15 if int(t * 2.2) % 2 else 1)
    c.drawRect(skia.Rect.MakeXYWH(x + w + 2, y - 0.9 * size, 2.5, 1.05 * size), paint(cursor, alpha=blink))
    return done


def hero(c, t, t0, s, cx, baseline, size=None, stagger=0.07, d=0.75, sweep=(0.95, 0.9), colors=("#ffffff", KICKER)):
    """大字（版本号）：每个字在遮罩里从下面升起，错开 stagger 秒；字面是白到浅蓝的竖向渐变（全片只有这里用渐变字）；
    升完以后一道扫光掠过。以 cx 居中，baseline 是基线。"""
    size = size or TYPE.hero
    ls = -0.045 * size
    widths = [measure(ch, size, 600, ls=ls) for ch in s]
    vw = sum(widths) + 2 * 0.04 * size
    vx, vy, vh = cx - vw / 2, baseline - 0.86 * size, 1.02 * size
    c.save()
    c.clipRect(skia.Rect.MakeXYWH(vx, vy, vw, vh))
    x = vx + 0.04 * size
    for i, (ch, w) in enumerate(zip(s, widths)):
        dy = (1 - P(t, t0 + i * stagger, d, EASE.emphasis)) * 1.05 * vh
        if dy < vh:
            grad = linear_gradient(0, vy + dy, 1, vh, 180, [(colors[0], 0.3), (colors[1], 1)])
            text(c, x, baseline + dy, ch, size, 600, ls=ls, paint=paint(shader=grad))
        x += w
    if sweep and (sa := P(t, t0 + sweep[0] - 0.05, 0.1)) > 0:
        bw = 2.5 * vw
        bx = vx + (vw - bw) * lerp(1.03, -0.03, P(t, t0 + sweep[0], sweep[1], EASE.drift))
        band = linear_gradient(bx, vy, bw, vh, 100, [("transparent", 0.44), ("rgba(255,255,255,.95)", 0.5), ("transparent", 0.56)])
        with gfx.readable(0):  # the sweep is light over the same glyphs, not more text
            text(c, vx + 0.04 * size, baseline, s, size, 600, ls=ls, paint=paint(shader=band, alpha=sa))
    c.restore()


def end_card(c, t, t0, version, site=SITE, facts=(), until=None):
    """片尾：字标由虚变实，版本号逐字升起、一道扫光，可选一行事实（最多三条 (大字, 小字)，大字可以是 t 的函数，
    比如滚动的数字），最后是官网。镜头缓慢推近，一直停到最后一帧（公众号封面和结尾图取这一帧）。until：片长。"""
    if (a := P(t, t0, 0.2)) <= 0:
        return
    until = until if until is not None else t0 + 3
    push = 1 + 0.02 * P(t, t0 + 0.45, max(0.1, until - t0 - 0.45), EASE.drift)
    logo_y, base = (138, 338) if facts else (178, 384)
    with layer(c, alpha=a):
        c.translate(640, 360)
        c.scale(push, push)
        c.translate(-640, -360)
        if (lg := P(t, t0 + 0.05, 0.6, EASE.emphasis)) > 0:
            k = 1.06 - 0.06 * lg
            with layer(c, alpha=lg, blur=(1 - lg) * 10, bounds=(480, logo_y - 60, 800, logo_y + 110)):
                c.translate(640, logo_y + 22)
                c.scale(k, k)
                logo(c, -22 * LOGO_AR, -22, 44)
        hero(c, t, t0 + 0.25, version, 640, base)
        y = base + 60
        if facts:
            cols = [(b(t) if callable(b) else b, s) for b, s in facts]
            inner = [max(measure(b, TYPE.title, 600, ls=-0.88), measure(s, TYPE.small)) for b, s in cols]
            x = (1280 - (sum(inner) + 68 * len(cols) + len(cols) - 1)) / 2
            for i, ((b, s), iw) in enumerate(zip(cols, inner)):
                if (p := P(t, t0 + 0.95 + i * 0.11, 0.6, EASE.enter)) > 0:
                    with layer(c, alpha=p):
                        c.translate(0, (1 - p) * 10)
                        if i:
                            c.drawRect(skia.Rect.MakeXYWH(x, y, 1, 84), paint("rgba(255,255,255,.14)"))
                        cx = x + (1 if i else 0) + 34 + iw / 2
                        text(c, cx, y + 46, b, TYPE.title, 600, FG, ls=-0.88, align="center")
                        text(c, cx, y + 78, s, TYPE.small, color="rgba(255,255,255,.55)", align="center")
                x += iw + 68 + (1 if i else 0)
            y += 84 + 40
        if (sa := P(t, t0 + (1.4 if facts else 1.0), 0.6, EASE.enter)) > 0:
            with layer(c, alpha=sa):
                text(c, 640, y + 30 + (1 - sa) * 8, site, TYPE.sub, 400, MUTED, align="center")
