"""<片名> · 亮色融合风格（Apple 亮色 × Google）。设计文档：scenes/<名>.md。风格指南：styles/bright.md。

骨架：两拍加片尾，演示这种风格的招牌镜头（白底上很淡的极光、从虚到实升起的大标题、浮起的磨砂玻璃窗口、轻轻一弹的
胶囊、bento 格子和滚动的数字、渐变字面的版本号）和场景契约的每一部分。字和数字都是示意，按目标改写、替换或删掉。
复制成 scenes/<名>.py 就能渲染：uv run motion example <名>

frame(c, t) 只由 t 决定画面。坐标是 1280×720 的设计单位。片子自己的字用 B.TYPE 的四档，窗口里的界面字用 B.UI。
"""
from types import SimpleNamespace

from motion import E, P, box, clamp, css3d, layer, lerp, linear_gradient, perspective, rotateX, scale, text, translate
from motion.styles import bright as B

SIZE, FPS = (1280, 720), 60

# ---------------------------------------------------------------- 节拍
CUTS = {
    "full": dict(duration=13.0, hero=0.2, win=1.0, chips=1.9, hero_out=(4.6, 0.35), bento=5.0, count=(5.6, 1.2),
                 bento_out=(9.4, 0.35), end=9.8),
    "gif": dict(duration=10.0, hero=0.15, win=0.7, chips=1.3, hero_out=(3.4, 0.3), bento=3.7, count=(4.1, 0.9),
                bento_out=(6.8, 0.3), end=7.1),
}
T = SimpleNamespace(**CUTS["full"])
DURATION = T.duration

SECTIONS = [
    {"name": "1-hero", "to": "hero_out"},
    {"name": "2-bento", "from": "bento", "to": "bento_out", "hold": 1.0},
    {"name": "3-end", "from": "end", "hold": 1.0},
]

# ---------------------------------------------------------------- 内容（示意）
EYEBROW, HEADLINE = "功能名", "标题写一件具体的事"
CHIPS = ["第一步", "第二步", "第三步"]
STAT = ("数字的说明", 20, 100, "GB")
VERSION = "V0.0"


def hero(c, t):
    if P(t, *T.hero_out, B.EASE.exit) >= 1:
        return
    with B.leaving(c, t, T.hero_out):
        s = t - T.hero
        B.shape(c, 1120, 140, 46 * B.pop(t, T.hero + 0.5), "clover", B.TONAL.cyan, rot=s * 16)
        B.eyebrow(c, t, T.hero, EYEBROW, 640, 120, align="center")
        B.headline(c, t, T.hero + 0.1, HEADLINE, 640, 190, align="center")
        p, a = P(t, T.win, 1.0, B.EASE.enter), clamp(P(t, T.win, 0.5))
        if a <= 0:
            return
        c.save()  # 磨砂玻璃窗口升起、从微微后仰放平：一张产品照
        c.concat(css3d(640, 430, perspective(1400), rotateX(lerp(12, 0, p)), translate(0, (1 - p) * 40),
                       scale(lerp(0.95, 1, p))))
        with layer(c, alpha=a):
            B.glass(c, 240, 250, 800, 380)
            B.tile(c, 264, 274, 480, 332, r=18)  # 画面放这里：真实的数据图或界面
            text(c, 504, 446, "数据图或界面", B.UI.base, 500, B.GRAY2, align="center")
            x = 768
            for i, name in enumerate(CHIPS):  # 右边一列：胶囊轻轻弹出
                if t >= T.chips + 0.25 * i:
                    with B.popped(c, t, T.chips + 0.25 * i, x + 60, 300 + 48 * i, B.SPRING.fast):
                        B.chip(c, x, 285 + 48 * i, name, "check", icon_color=B.GREEN)
        c.restore()


def bento(c, t):
    if t < T.bento or P(t, *T.bento_out, B.EASE.exit) >= 1:
        return
    label, lo, hi, unit = STAT
    with B.leaving(c, t, T.bento_out):
        B.eyebrow(c, t, T.bento, EYEBROW, 96, 132)
        with B.tile_in(c, t, T.bento + 0.1, 96, 160, 560, 460):
            v = round(lerp(lo, hi, P(t, *T.count, E.outExpo)))
            text(c, 136, 222, label, B.TYPE.label, 600, B.GRAY)
            x = 136 + text(c, 136, 410, f"{v}", B.TYPE.hero, 600, B.INK, ls=-2.8) + 12
            text(c, x, 410, unit, B.TYPE.body, 600, B.INK)
            box(c, 136, 532, 480, 10, 5, bg=B.TILE2)
            fw = 480 * v / hi
            box(c, 136, 532, fw, 10, 5, shader=linear_gradient(136, 0, fw, 1, 90, [(B.GRADIENT[0], 0), (B.GRADIENT[1], 1)]))
        with B.tile_in(c, t, T.bento + 0.25, 680, 160, 504, 220, B.TONAL.blue):  # 一块色调格子：这一屏的重点
            text(c, 720, 306, "10×", B.TYPE.hero, 600, B.ACCENT, ls=-2.8)
            text(c, 720, 350, "另一个数字的说明", B.TYPE.label, 600, B.INK)
        with B.tile_in(c, t, T.bento + 0.4, 680, 400, 504, 220):
            s = t - T.bento
            B.shape(c, 932, 510, 70 * B.pop(t, T.bento + 0.6), "cookie9", B.TONAL.yellow, rot=s * 12)


def frame(c, t):
    B.stage(c)
    B.aurora(c, t, 1 - 0.4 * P(t, T.hero_out[0], 0.6) + 0.4 * P(t, T.end - 0.4, 0.6))
    hero(c, t)
    bento(c, t)
    B.end_card(c, t, T.end, VERSION)


def use_cut(name):
    """切到另一份时间轴（motion render|still|gif|example|text --cut 名称）。"""
    global T, DURATION
    T = SimpleNamespace(**CUTS[name])
    DURATION = T.duration
