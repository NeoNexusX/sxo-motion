"""<片名> · <风格>。设计文档：scenes/<名>.md。

骨架：演示场景契约的每一部分。标题、卡片、数字、片尾都只是示意，按目标改写、替换或删掉，
节拍、小节、时长也一样。复制到 scenes/<名>.py 后就能直接渲染：uv run motion still --sheet <名>

frame(c, t) 由 t 决定整幅画面：不读真实时间，不依赖上一帧，随机数用 hash01() 这类确定性的。
坐标是 SIZE 的设计单位，渲染时按输出尺寸缩放。文字宽度实时测量，改文案不用手调坐标。
"""
from types import SimpleNamespace

import skia

from motion import (E, P, S, box, draw_image, draw_svg, gfx, hash01, layer, lerp, measure, noise_tile, once, paint,
                    radial_gradient, text)

SIZE, FPS = (1280, 720), 60

# ---------------------------------------------------------------- 节拍：时间点都写在这里，画面代码只引用名字
# 一套画面，两份时间轴。full 给视频和网页；gif 给公众号：更紧凑、关掉逐帧变化的颗粒。
# (开始, 时长) 是一段补间，单个数字是一个时刻。改节奏只动这里的数字。
CUTS = {
    "full": dict(duration=8.0, grain=True,
                 title=(0.4, 0.9),   # 标题升起
                 card=2.6,           # 卡片弹出
                 count=(2.9, 1.2),   # 数字滚动
                 leave=(5.3, 0.4),   # 标题和卡片退场
                 end=5.5),           # 片尾
    "gif": dict(duration=6.0, grain=False,
                title=(0.3, 0.7), card=1.9, count=(2.1, 0.9), leave=(3.9, 0.3), end=4.1),
}
T = SimpleNamespace(**CUTS["full"])  # 当前时间轴，见 use_cut()
DURATION = T.duration

# ---------------------------------------------------------------- 小节：公众号 GIF 和分段视频按这里切
# 起止写节拍名，两份时间轴都能用。每节从上一拍完全退场之后开始，停在这一节画面最完整的那一刻。
SECTIONS = [
    {"name": "1-main", "to": "leave"},
    {"name": "2-end", "from": "end", "hold": 1.0},  # 结尾要读的信息多停一会儿
]

# ---------------------------------------------------------------- 内容（示意）
TITLE, SUBTITLE = "标题写在这里", "一句话说明这支片子讲什么"
STAT_FROM, STAT_TO, STAT_UNIT, STAT_LABEL = 20, 100, "GB", "数字的说明"
OUTRO = "收尾的一句"

# ---------------------------------------------------------------- 风格（示意）：颜色、字号集中写，画面代码只引用名字
BG, FG, MUTED, ACC = "#05060a", "#f4f4f5", "#a1a1aa", "#7fb0ff"
LOGO_AR = 959.1 / 300.7  # assets/logo-dark.svg 的宽高比


def backdrop(c):
    """不变的层用 once()：每个进程只栅格化一次。"""
    def draw(cv):
        cv.drawPaint(paint(shader=radial_gradient(640, 400, 700, 420, [("rgba(37,99,235,.26)", 0), ("transparent", 0.75)])))
    draw_image(c, once("backdrop", 1280, 720, draw), 0, 0, 1280, 720)


def title(c, t):
    p, out = P(t, *T.title, E.outExpo), P(t, *T.leave, E.inCubic)
    if p <= 0 or out >= 1:
        return
    with layer(c, alpha=min(1, p * 1.4) * (1 - out)):
        c.translate(0, (1 - p) * 28 - out * 16)
        text(c, 640, 250, TITLE, 60, 600, FG, ls=-0.6, align="center")
        text(c, 640, 298, SUBTITLE, 22, color=MUTED, align="center")


def card(c, t):
    """弹簧弹出 + 数字滚动。数字变宽时整行重新居中。"""
    a, out = P(t, T.card, 0.25), P(t, *T.leave, E.inCubic)
    if a <= 0 or out >= 1:
        return
    k = S(t, T.card, 300, 20)  # 阻尼比 ≈ 0.58：明显回弹一下
    n = round(lerp(STAT_FROM, STAT_TO, P(t, *T.count, E.outExpo)))
    with layer(c, alpha=a * (1 - out)):
        c.translate(640, 455)
        c.scale(0.92 + 0.08 * k, 0.92 + 0.08 * k)
        box(c, -180, -70, 360, 140, 22, bg="rgba(255,255,255,.06)", border=(1, "rgba(255,255,255,.12)"),
            shadow=(0, 24, 60, -20, "rgba(0,0,0,.7)"))
        w = measure(f"{n}", 56, 600) + 10 + measure(STAT_UNIT, 24, 600)
        x = -w / 2 + text(c, -w / 2, 12, f"{n}", 56, 600, FG) + 10
        text(c, x, 12, STAT_UNIT, 24, 600, ACC)
        text(c, 0, 48, STAT_LABEL, 15, color=MUTED, align="center")


def end_card(c, t):
    """logo 由虚变实，一句话逐字从遮罩里升起，镜头慢推。"""
    if (a := P(t, T.end, 0.3)) <= 0:
        return
    push = 1 + 0.025 * P(t, T.end, DURATION - T.end, E.inOutSine)
    with layer(c, alpha=a):
        c.translate(640, 360)
        c.scale(push, push)
        c.translate(-640, -360)
        lg = P(t, T.end + 0.05, 0.6, E.outExpo)
        with layer(c, alpha=lg, blur=(1 - lg) * 8, bounds=(480, 180, 800, 300)):
            draw_svg(c, "logo-dark.svg", 640 - 44 * LOGO_AR / 2, 210, 44 * LOGO_AR, 44)
        size = 88
        widths = [measure(ch, size, 600) for ch in OUTRO]
        x, y = 640 - sum(widths) / 2, 380
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(x - 8, y - size, sum(widths) + 16, size * 1.3))
        for i, (ch, w) in enumerate(zip(OUTRO, widths)):
            dy = (1 - P(t, T.end + 0.25 + i * 0.06, 0.7, E.outExpo)) * size * 1.25
            text(c, x, y + dy, ch, size, 600, FG)
            x += w
        c.restore()


def grain(c, t):
    """胶片颗粒：每秒 24 次随机偏移（确定性的伪随机）。GIF 版关掉：256 色下会变成满屏噪点。"""
    if not T.grain:
        return
    g = int(t * 24)
    m = skia.Matrix.MakeAll(1 / gfx.DPR, 0, hash01(g) * 220, 0, 1 / gfx.DPR, hash01(g + 7) * 220, 0, 0, 1)
    shader = noise_tile(scale=gfx.DPR).makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat, gfx.NEAREST, m)
    c.drawPaint(paint(shader=shader, alpha=0.08, blend=skia.BlendMode.kOverlay))


def frame(c, t):
    c.clear(gfx.color(BG))
    backdrop(c)
    title(c, t)
    card(c, t)
    end_card(c, t)
    grain(c, t)


def use_cut(name):
    """切到另一份时间轴。引擎载入场景后在每个渲染进程里调用（motion render|still|gif --cut 名称）。
    用了 3D 图层的话，在这里同步改图层的 start / end / params。"""
    global T, DURATION
    T = SimpleNamespace(**CUTS[name])
    DURATION = T.duration
