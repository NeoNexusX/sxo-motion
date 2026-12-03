"""<片名> · Google 风格（参考 Material 3 Expressive）。设计文档：scenes/<名>.md。风格指南：styles/google.md。

骨架：两拍加片尾，演示 Google 风格的招牌镜头（会变形的形状弹出来、逐字弹起的标题、从形状里长出来的色调容器、
片尾的饼干形色块）和场景契约的每一部分。字和数字都是示意，按目标改写、替换或删掉。
复制成 scenes/<名>.py 就能渲染：uv run motion example <名>

frame(c, t) 只由 t 决定画面。坐标是 1280×720 的设计单位。片子自己的字用 G.TYPE 的四档。
"""
from types import SimpleNamespace

from motion import E, P, layer, lerp, text
from motion.icons import icon
from motion.styles import google as G

SIZE, FPS = (1280, 720), 60

# ---------------------------------------------------------------- 节拍
CUTS = {
    "full": dict(duration=13.0, hero=0.3, hero_out=(4.0, 0.3), grow=4.4, count=(5.0, 1.2), grow_out=(8.4, 0.3),
                 end=8.9),
    "gif": dict(duration=10.0, hero=0.2, hero_out=(3.0, 0.25), grow=3.3, count=(3.8, 0.9), grow_out=(6.2, 0.25),
                end=6.6),
}
T = SimpleNamespace(**CUTS["full"])
DURATION = T.duration

SECTIONS = [
    {"name": "1-hero", "to": "hero_out"},
    {"name": "2-number", "from": "grow", "to": "grow_out", "hold": 1.0},
    {"name": "3-end", "from": "end", "hold": 1.0},
]

# ---------------------------------------------------------------- 内容（示意）
LABEL, HEADLINE, LINE = "功能名", "标题写一件具体的事", "一句话说明，可以不要"
STAT = (20, 100, "GB", "数字的说明")
VERSION = "V0.0"


def leave(t, out):
    """退场：快速淡出、稍微缩小（效果类的变化不弹）。返回 (透明度, 缩放)。"""
    p = P(t, *out, E.inCubic)
    return 1 - p, 1 - 0.04 * p


def hero(c, t):
    a, k = leave(t, T.hero_out)
    if a <= 0 or t < T.hero:
        return
    with layer(c, alpha=a):
        c.translate(640, 360)
        c.scale(k, k)
        c.translate(-640, -360)
        s = t - T.hero
        k0 = G.pop(t, T.hero)
        G.shape(c, 1000, 330, 250 * k0, "cookie9", G.PRIMARY_CONTAINER, rot=s * 10)
        if k0 > 0.3:  # 形状也是容器：放这个功能的图标（示意）
            icon(c, "spark", 1000 - 70 * k0, 330 - 70 * k0, 140 * k0, G.PRIMARY)
        G.shape(c, 1150, 560, 70 * G.pop(t, T.hero + 0.12), "clover", G.TERTIARY_CONTAINER, rot=-s * 16)
        G.shape(c, 820, 150, 46 * G.pop(t, T.hero + 0.2), "squircle", G.SECONDARY_CONTAINER, rot=s * 22)
        if (ca := P(t, T.hero + 0.2, 0.25)) > 0:
            with layer(c, alpha=ca):
                c.translate(0, (1 - G.pop(t, T.hero + 0.2, G.SPRING.fast)) * 10)
                G.chip(c, 96, 226, LABEL, G.PRIMARY_CONTAINER, G.ON_PRIMARY_CONTAINER)
        G.headline(c, t, T.hero + 0.3, HEADLINE, 96, 340)
        if (la := P(t, T.hero + 0.9, 0.4, E.outCubic)) > 0:
            with layer(c, alpha=la):
                text(c, 96, 404 + (1 - la) * 10, LINE, G.TYPE.title, 400, G.ON_VAR)


def number(c, t):
    a, k = leave(t, T.grow_out)
    if a <= 0 or t < T.grow:
        return
    lo, hi, unit, note = STAT
    with layer(c, alpha=a):
        c.translate(640, 360)
        c.scale(k, k)
        c.translate(-640, -360)
        s = t - T.grow
        G.shape(c, 1060, 600, 120 * G.pop(t, T.grow + 0.3), "flower", G.TERTIARY_CONTAINER, rot=-s * 12)
        g = G.grow(c, t, T.grow, 96, 150, 760, 420, G.PRIMARY, r=48, origin=(1000, 330, 200))  # 一个画面一块饱和色
        if (ia := P(t, T.grow + 0.35, 0.3)) > 0 and g > 0.6:
            with layer(c, alpha=ia):
                v = round(lerp(lo, hi, P(t, *T.count, E.outExpo)))
                x = 152 + text(c, 152, 400, f"{v}", G.TYPE.display, 600, G.ON_PRIMARY, ls=-2) + 16
                text(c, x, 400, unit, G.TYPE.title, 600, G.ON_PRIMARY)
                text(c, 152, 470, note, G.TYPE.label, 500, "rgba(255,255,255,.82)")


def frame(c, t):
    G.surface(c)
    hero(c, t)
    number(c, t)
    G.end_card(c, t, T.end, VERSION)


def use_cut(name):
    """切到另一份时间轴（motion render|still|gif|example|text --cut 名称）。"""
    global T, DURATION
    T = SimpleNamespace(**CUTS[name])
    DURATION = T.duration
