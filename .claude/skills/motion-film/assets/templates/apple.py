"""<片名> · Apple 风格。设计文档：scenes/<名>.md。风格指南：.claude/skills/motion-film/styles/apple.md。

骨架：三拍加片尾，演示 Apple 风格的招牌镜头（发光的玻璃输入框、带景深的倾斜界面和扫光、遮罩里滚动的标题、
浮起的数据卡片、逐字升起的版本号）和场景契约的每一部分。字、界面、数字都是示意，按目标改写、替换或删掉。
复制成 scenes/<名>.py 就能渲染：uv run motion example <名>

frame(c, t) 只由 t 决定画面。坐标是 1280×720 的设计单位。片子自己的字用 A.TYPE 的四档，重画的界面里的字用 A.UI。
"""
from types import SimpleNamespace

import skia

from motion import E, P, box, bump, layer, lerp, paint, perspective, rotateX, rotateZ, scale, text, translate
from motion.icons import icon
from motion.styles import apple as A

SIZE, FPS = (1280, 720), 60

# ---------------------------------------------------------------- 节拍
CUTS = {
    "full": dict(duration=16.0, grain=0.09,
                 ask=(0.6, 0.06), send=2.9, ask_out=(3.2, 0.4),       # 输入框：问题逐字打出（开始、每字秒数）、发送、离场
                 bench=3.3, rack=(4.2, 0.6), sweep=(5.0, 1.6),        # 倾斜的界面：出现、焦点拉过来、一道扫光
                 draw=(5.4, 0.9), bench_out=(8.2, 0.5),               # 选区画出来；界面后退
                 cap1=4.4, cap2=6.6,                                  # 两个标题
                 stat=8.6, fill=(9.1, 1.2), stat_out=(11.6, 0.45),    # 浮起的卡片：数值条、数字
                 end=12.3),                                           # 片尾
    "gif": dict(duration=12.0, grain=0.0,
                ask=(0.4, 0.05), send=2.1, ask_out=(2.3, 0.3), bench=2.4, rack=(3.0, 0.5), sweep=(3.5, 1.2),
                draw=(3.8, 0.7), bench_out=(6.0, 0.4), cap1=3.2, cap2=4.9, stat=6.4, fill=(6.8, 0.9),
                stat_out=(8.7, 0.35), end=9.2),
}
T = SimpleNamespace(**CUTS["full"])
DURATION = T.duration

SECTIONS = [
    {"name": "1-ask", "to": "ask_out"},
    {"name": "2-bench", "from": "ask_out+0.4", "to": "bench_out"},
    {"name": "3-stat", "from": "stat", "to": "stat_out", "hold": 1.0},
    {"name": "4-end", "from": "end", "hold": 1.0},
]

# ---------------------------------------------------------------- 内容（示意）
QUESTION = "用一句话问这支片子要回答的问题"
CAPS = [("功能名", "标题写一件具体的事"), ("功能名", "第二个标题，也写事实")]
STAT = ("卡片标题", 20, 100, "GB", "数字的说明")
VERSION = "V0.0"

PW, PH = 1440, 880  # 倾斜界面的平面尺寸（平面自己的坐标）


def prompt_bar(c, t):
    """S1：发光的玻璃输入框从虚变实，问题逐字打出，按下发送；然后变虚离场。"""
    a_in, out = P(t, 0.3, 0.6, A.EASE.emphasis), P(t, *T.ask_out, A.EASE.handoff)
    if (alpha := a_in * (1 - out)) <= 0.002:
        return
    x, y, w, h = 210, 314, 860, 92
    A.halo(c, x, y, w, h, t, 0.75 * alpha)
    with layer(c, alpha=alpha, blur=(1 - a_in) * 12 + out * 10, bounds=(x - 140, y - 120, x + w + 140, y + h + 160)):
        c.translate(x, y + (1 - a_in) * 16)
        A.glass(c, w, h, 28, t)
        A.logo(c, 26, 33, 26)
        A.typewriter(c, 26 + 26 * A.LOGO_AR + 18, 56, QUESTION, t, *T.ask, A.TYPE.sub)
        k = 1 - 0.12 * bump(t, T.send, 0.25)  # 按下
        c.translate(816, 46)
        c.scale(k, k)
        c.drawCircle(0, 0, 28, paint("#fff"))
        icon(c, "send", -12, -12, 24, "#0a0a0b")


def bench_ui(c, t):
    """倾斜界面的内容，平面坐标 1440×880。只画这一拍要讲的：标题栏、画布、一个选区；其余是不带字的灰块。"""
    box(c, 0, 0, PW, PH, 26, bg="#0e1014", border=(1, "rgba(255,255,255,.07)"))
    text(c, 28, 52, "数据集名称", A.UI.lg, 600, A.FG)
    for i, w in enumerate((120, 84, 96)):  # 工具栏：不带字的灰块
        box(c, 28 + sum((120, 84, 96)[:i]) + 10 * i, 76, w, 28, 999, border=(1, A.LINE))
    box(c, 28, 120, 1040, 600, 12, bg="#050505")
    text(c, 52, 694, "数据图放这里：真实数据，或以真实数据为蓝本生成", A.UI.base, color=A.MUTED)  # 占位，交付前换掉
    box(c, 1100, 28, 312, 824, 16, bg="#1b1d22", border=(1, A.LINE))
    for i in range(6):
        box(c, 1120, 64 + 52 * i, 272 - 40 * (i % 3), 14, 7, bg="rgba(255,255,255,.07)")
    if (d := P(t, *T.draw, A.EASE.handoff)) > 0:  # 唯一的动作：选区画出来，带辉光
        def ring(cv):
            cv.drawArc(skia.Rect.MakeXYWH(388, 290, 320, 220), -90, 360 * d, False, paint(A.SELECT, stroke=3))
        A.glow(c, ring, (340, 240, 760, 560), sigma=7, res=4 / 3)


def bench(c, t):
    p_in, recede = P(t, T.bench, 0.8, A.EASE.enter), P(t, *T.bench_out, A.EASE.handoff)
    truck = P(t, T.bench, T.bench_out[0] - T.bench, E.linear)  # 镜头一直在横移，直到界面后退
    A.plane(c, lambda cv: bench_ui(cv, t), PW, PH, -40, 30,
            [perspective(1500), rotateX(30), rotateZ(lerp(-12, -9.5, truck)), translate(lerp(70, -60, truck), -30),
             scale((1.08 - 0.08 * p_in) * (1 - 0.08 * recede))],
            alpha=p_in * (1 - recede), focus=P(t, *T.rack, A.EASE.handoff), recede=recede, sweep=P(t, *T.sweep, A.EASE.drift))


def stat_card(c, t):
    title, lo, hi, unit, note = STAT

    def body(cv):
        icon(cv, "zap", 24, 22, 18, A.ACCENT)
        text(cv, 52, 37, title, A.UI.base, 600, A.FG)
        v = lerp(lo, hi, P(t, *T.fill, A.EASE.emphasis))
        x = 24 + text(cv, 24, 118, f"{round(v)}", A.TYPE.title, 600, A.FG, ls=-0.88) + 10
        text(cv, x, 118, unit, A.TYPE.sub, 600, A.KICKER)
        A.bar(cv, 24, 146, 552, v / hi)
        text(cv, 24, 196, note, A.TYPE.small, color=A.MUTED)
    A.card(c, t, 70, 250, 600, 230, body, T.stat, T.stat_out[0])


def frame(c, t):
    A.stage(c)
    to_bench = P(t, T.ask_out[0], 0.7, A.EASE.handoff)
    A.glows(c, "center", (1 - to_bench) * P(t, 0, 0.8))
    A.glows(c, "left", to_bench * (1 - 0.5 * P(t, T.end - 0.25, 0.6)))
    bench(c, t)
    A.captions(c, t, [(*CAPS[0], T.cap1, None), (*CAPS[1], T.cap2, T.bench_out[0] - 0.1)])
    stat_card(c, t)
    A.captions(c, t, [("功能名", "一个具体的数字", T.stat, T.stat_out[0])])
    A.end_card(c, t, T.end, VERSION, until=DURATION)
    A.grain(c, t, T.grain)
    A.vignette(c)
    prompt_bar(c, t)  # 玻璃输入框和它的光晕压在最上面


def use_cut(name):
    """切到另一份时间轴（motion render|still|gif|example|text --cut 名称）。"""
    global T, DURATION
    T = SimpleNamespace(**CUTS[name])
    DURATION = T.duration
