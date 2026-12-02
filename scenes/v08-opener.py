"""V0.8 news opener · dark UI depth. 16:9, no audio. Storyboard, timing and palette: DESIGN.md.

frame(c, t) draws the whole picture for time t (pure function of t). Coordinates are CSS px of a 1280x720 stage;
the renderer scales to the output size. Text widths are measured live, so copy changes re-flow by themselves.

Two cuts share these pictures (CUTS below): "full", the 25 s film, and "gif", the 15 s cut for the GIF.
"""
import math

from types import SimpleNamespace

import skia

from motion import (E, P, S, box, bump, clamp, conic_gradient, css3d, draw_image, draw_svg, fade, fade_color, hash01, image,
                    layer, lerp, linear_gradient, masked, measure, noise_tile, once, paint, perspective,
                    radial_gradient, raster, rich, rotateX, rotateZ, rrect, scale, text, translate, typed)
from motion import gfx
from motion.three import Three

SIZE, FPS = (1280, 720), 60

# ---------------------------------------------------------------- the score: every beat, in film seconds
# One set of pictures, two cuts. "full" is the 25 s film. "gif" is the 15 s cut for the GIF: the same motions a
# little quicker and with short holds, without the 减去 step, and without film grain (256 colours would turn it
# into noise). (start, duration) pairs are tween windows; moments that follow from these are derived in the code.
CUTS = {
    "full": dict(
        duration=25.0, grain=True,
        type=(1.0, 0.085),  # the question is typed: start, seconds per character
        send=3.3,  # prompt sent; before it, time to read the question
        morph=(3.8, 0.8),  # the prompt bar becomes the answer card
        bench=3.95,  # the workbench appears behind the answer
        tools=(4.4, 0.35, 0.5),  # tool calls: first, stagger between them, spin before each check
        stream=(5.0, 1.8),  # the answer streams in
        cand=6.9, bar=0.9,  # candidate card springs in; how long its confidence bar takes
        rack=(8.8, 0.6),  # rack focus from the answer to the workbench
        sweep=(9.4, 1.6),  # one light sweep across the workbench
        ellipse=(9.3, 0.9),  # ROI ellipse dragged
        roi_ok=10.2,  # ellipse committed; everything outside dims
        op2=11.2,  # switch to 减去
        circ=(11.3, 0.7),  # circle dragged
        cut_ok=12.0, cut_d=0.5,  # the circle is subtracted from the ROI
        kmeans=13.1, km_d=0.9,  # KMeans wipe from the ROI centre
        upload=15.0,  # the workbench recedes; the globe and the upload card come in
        stretch=(16.0, 0.8),  # the limit track grows from 20 GB to 100 GB
        up=(16.7, 1.4),  # the 84 GB file uploads
        rows=0.35,  # the upload dialog's rows appear this long after the dialog
        cdn=18.8, card2=0.45,  # globe in focus; the comparison card appears this long after
        open=19.9, slow=1.2, fast=0.12,  # the dataset opened twice: from the origin, from the nearest edge (10x)
        end=22.0,  # end card
        cap=(0.75, 0.45, 0.45),  # captions: roll between two titles, fade in, lift away
        build=dict(logo=0.05, ver=0.25, ver_i=0.07, ver_d=0.75, sweep=0.95, sweep_d=0.9,  # end card, offsets from `end`
                   stats=0.95, stats_i=0.11, stats_d=0.6, gb=1.1, x10=1.2, roll=1.0),
    ),
    "gif": dict(
        duration=15.0, grain=False,
        type=(0.9, 0.07), send=2.3, morph=(2.7, 0.7), bench=2.85,
        tools=(3.2, 0.27, 0.4), stream=(3.7, 1.1), cand=4.85, bar=0.7, rack=(5.9, 0.5), sweep=(6.5, 1.4),
        ellipse=(6.3, 0.75), roi_ok=7.05, op2=None, circ=None, cut_ok=None, cut_d=0.4, kmeans=7.7, km_d=0.75,
        upload=8.9, stretch=(9.6, 0.6), up=(10.0, 0.9), rows=0.25, cdn=11.1, card2=0.35, open=12.1, slow=0.9, fast=0.09,
        end=13.2, cap=(0.6, 0.3, 0.3),
        build=dict(logo=0.05, ver=0.2, ver_i=0.05, ver_d=0.6, sweep=0.7, sweep_d=0.8, stats=0.65, stats_i=0.08,
                   stats_d=0.5, gb=0.7, x10=0.8, roll=0.7),
    ),
}
T = SimpleNamespace(**CUTS["full"])  # the cut in use; see use_cut()
DURATION = T.duration

# ---------------------------------------------------------------- copy (placeholders, see DESIGN.md "发布前要处理的")
QUESTION = "这个离子可能是什么代谢物？"
DATASET = "Mouse_WholeBody_MALDI_Positive"
MZ = "798.5410"
TOOLS = [("读取数据集上下文", "选中离子 · 聚类"), ("HMDB · KEGG 检索", "3 个候选"), ("PubMed 文献证据", "5 篇")]
ANSWER = [("首选候选是 ", 400), ("PC(34:1) [M+K]", 600), ("+", "sup"), ("，质量误差 0.6 ppm，在肝脏区域富集，与甘油磷脂代谢通路吻合。", 400)]
CANDIDATE, PPM, EVIDENCE = "PC(34:1) [M+K]", "0.6 ppm", ["HMDB0007972", "KEGG map00564", "PubMed ×5"]
# answer as styled runs (text, size, weight, color, mono, letter-spacing, baseline shift); <sup> = 1/1.2 size, raised size/3 + 1
ANSWER_RUNS = tuple((seg, 16 / 1.2, 600, "#f4f4f5", False, 0.0, -(16 / 3 + 1)) if st == "sup" else (seg, 16, st, "#f4f4f5", False, 0.0, 0.0)
                    for seg, st in ANSWER)

# ---------------------------------------------------------------- palette
BG, FG, MUTED, MUTED2 = "#040507", "#f4f4f5", "#a1a1aa", "#9ca3af"  # MUTED2: workbench muted
LINE = "rgba(255,255,255,.09)"
OK, ACC, TBX_ACC = "#10b981", "#7fb0ff", "#6d8dff"
ROI, CUT = "#6ea8ff", "#ff5c8a"
INFERNO = ["rgb(0,0,4)", "rgb(40,11,84)", "rgb(101,21,110)", "rgb(159,42,99)", "rgb(212,72,66)", "rgb(245,125,21)", "rgb(250,193,39)", "rgb(252,255,164)"]
LOGO_AR = 959.1 / 300.7


def logo(c, x, y, h, alpha=1.0):
    draw_svg(c, "logo-dark.svg", x, y, h * LOGO_AR, h, alpha=alpha)


# ---------------------------------------------------------------- icons (lucide-style strokes, 24x24)
def _svg(body, sw=2.0, cap="round"):
    return (f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" '
            f'stroke-width="{sw}" stroke-linecap="{cap}" stroke-linejoin="round">{body}</svg>')


ICON = {
    "rect": _svg('<rect x="4.5" y="5.5" width="15" height="13" rx="2"/>', 1.8, "butt"),
    "ellipse": _svg('<ellipse cx="12" cy="12" rx="8.5" ry="5.5"/>', 1.8, "butt"),
    "lasso": _svg('<path d="M6 16c-1.5-4 1-9 6-9.5s7 2.5 5.5 5.5-6 3-8 1.5S11 9 14 10"/><path d="M6 16c.5 2 2 3 3.5 3"/>', 1.8),
    "poly": _svg('<path d="M5 17 8 6l9 2.5L19 16z"/><circle cx="5" cy="17" r="1.3" fill="currentColor"/><circle cx="8" cy="6" r="1.3" fill="currentColor"/>'
                 '<circle cx="17" cy="8.5" r="1.3" fill="currentColor"/><circle cx="19" cy="16" r="1.3" fill="currentColor"/>', 1.8, "butt"),
    "collect": _svg('<rect x="4.5" y="4.5" width="6" height="6" rx="1"/><rect x="13.5" y="4.5" width="6" height="6" rx="1"/>'
                    '<rect x="4.5" y="13.5" width="6" height="6" rx="1"/><path d="m14 16.5 2 2 3.5-3.5"/>', 1.8, "butt"),
    "down": _svg('<path d="m6 9 6 6 6-6"/>'),
    "up": _svg('<path d="m6 15 6-6 6 6"/>'),
    "right": _svg('<path d="m9 6 6 6-6 6"/>'),
    "chev": _svg('<path d="m6 9 6 6 6-6"/>', 2.4),
    "info": _svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
    "check": _svg('<path d="m5 12 5 5 9-10"/>', 3),
    "send": _svg('<path d="M12 19V5M6 11l6-6 6 6"/>', 2.4),
    "tune": _svg('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>', 1.8),
    "close": _svg('<path d="M6 6l12 12M18 6 6 18"/>'),
    "upload": _svg('<path d="M12 15V4M7 9l5-5 5 5"/><path d="M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"/>', 1.8),
    "file": _svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>', 1.6),
    "zap": _svg('<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>', 1.8),
}


def icon(c, name, x, y, s, col, alpha=1.0):
    draw_svg(c, ICON[name], x, y, s, s, col=col, alpha=alpha)


# ================================================================ S1: prompt bar -> answer card (shared element)
G0 = dict(x=210, y=314, w=860, h=92, r=28, rx=16)  # prompt bar
G1 = dict(x=64, y=105, w=540, h=510, r=22, rx=0)  # answer card
CHASE = [("rgba(59,130,246,0)", 0), ("#3b82f6", 70), ("#22d3ee", 120), ("#a78bfa", 170), ("rgba(167,139,250,0)", 230), ("rgba(59,130,246,0)", 360)]
HALO = [("transparent", 0), ("rgba(59,130,246,.55)", 70), ("rgba(34,211,238,.45)", 120), ("rgba(167,139,250,.45)", 170), ("transparent", 230), ("transparent", 360)]


def card_shell(c, w, h, r, a):
    """Dark glass: gradient body, soft drop shadow, 1.5px conic light-chase ring just outside the edge."""
    box(c, 0, 0, w, h, r, shader=linear_gradient(0, 0, w, h, 180, [("rgba(26,27,33,.94)", 0), ("rgba(14,15,19,.94)", 1)]),
        shadow=(0, 30, 80, -20, "rgba(0,0,0,.8)"))
    ring = skia.Path()
    ring.addRRect(rrect(-1.5, -1.5, w + 3, h + 3, r))
    ring.addRRect(rrect(0, 0, w, h, max(0, r - 1.5)))
    ring.setFillType(skia.PathFillType.kEvenOdd)
    c.drawPath(ring, paint(shader=conic_gradient(w / 2, h / 2, a, CHASE)))


def prompt(c, t):
    """Prompt bar content, card-local (860x92)."""
    logo(c, 26, 41.3, 30 / LOGO_AR)
    typed_to = T.type[0] + T.type[1] * len(QUESTION)
    w = text(c, 74, 55.5, typed(QUESTION, (t - T.type[0]) / T.type[1]), 29, color="#f5f5f6")
    blink = 1 if T.type[0] <= t <= typed_to else (0.15 if int(t * 2.2) % 2 else 1)  # solid while typing
    c.drawRect(skia.Rect.MakeXYWH(74 + w + 2, 55.5 - 0.9 * 29, 2.5, 1.05 * 29), paint("#60a5fa", alpha=blink))
    k = 1 - 0.12 * bump(t, T.send, 0.25)  # press
    c.save()
    c.translate(816, 46)
    c.scale(k, k)
    c.drawCircle(0, 0, 28, paint("#fff"))
    icon(c, "send", -12, -12, 24, "#0a0a0b")
    c.restore()


def answer(c, t):
    """Agent conversation, card-local (540x510); the pieces reveal over time."""
    # header
    logo(c, 16, 18.58, 0.74 * 16)
    x = 16 + 0.74 * 16 * LOGO_AR + 4
    x += text(c, x, 30, "Harness Agent", 16, 600, FG, ls=-0.16) + 10
    x += text(c, x, 29, "新对话", 13.76, color=MUTED) + 0.25 * 13.76
    icon(c, "chev", x, 18.95, 0.85 * 13.76, MUTED, alpha=0.7)
    icon(c, "tune", 482, 16.5, 16, MUTED)
    icon(c, "close", 508, 16.5, 16, MUTED)
    c.drawRect(skia.Rect.MakeXYWH(0, 49, 540, 1), paint("rgba(255,255,255,.08)"))

    # user message: context chip + bubble, right aligned at 518
    wm, wt = measure("m/z " + MZ, 11.84, mono=True), measure("选中离子", 11.84)
    cw = 22 + 7.33 + 6 + wm + 6 + wt
    x = 518 - cw
    box(c, x, 68, cw, 24, 999, border=(1, "rgba(255,255,255,.1)"))
    box(c, x + 11, 76.33, 7.33, 7.33, 2, shader=linear_gradient(x + 11, 76.33, 7.33, 7.33, 135, [("#fde725",), ("#21918c",), ("#440154",)]))
    text(c, x + 24.33, 84, "m/z " + MZ, 11.84, color=MUTED, mono=True)
    text(c, x + 30.33 + wm, 84, "选中离子", 11.84, color=MUTED)
    bw = measure(QUESTION, 16) + 28
    box(c, 518 - bw, 98, bw, 43, (16, 16, 4, 16), bg="rgba(255,255,255,.08)")
    text(c, 532 - bw, 125, QUESTION, 16, color=FG)

    # tool calls: spinner -> spring check, staggered
    for i, (name, detail) in enumerate(TOOLS):
        t0 = T.tools[0] + i * T.tools[1]
        tc, p, y = t0 + T.tools[2], P(t, t0, 0.25, E.outCubic), 155 + 24 * i
        if p <= 0:
            continue
        with layer(c, alpha=p):
            c.translate(0, (1 - p) * 6)
            if (sa := 1 - P(t, tc, 0.1)) > 0:
                c.save()
                c.translate(29, y + 9.5)
                c.rotate((t - t0) / T.tools[2] * 720)  # two turns, whatever the pace
                c.drawCircle(0, 0, 6, paint("rgba(127,176,255,.25)", stroke=2, alpha=sa))
                c.drawArc(skia.Rect.MakeXYWH(-6, -6, 12, 12), -135, 90, False, paint(ACC, stroke=2, alpha=sa))
                c.restore()
            if (oa := P(t, tc, 0.12)) > 0:
                k = 0.6 + 0.4 * S(t, tc, 400, 22)
                c.save()
                c.translate(29, y + 9.5)
                c.scale(k, k)
                with layer(c, alpha=oa):
                    c.drawCircle(0, 0, 7, paint("rgba(16,185,129,.18)"))
                    icon(c, "check", -4.5, -4.5, 9, OK)
                c.restore()
            text(c, 44, y + 14, name, 12.8, 500, FG)
            text(c, 518, y + 13, detail, 0.92 * 12.8, color=MUTED, align="right")

    # streamed answer: per-character fade over 2.5 characters
    n = (t - T.stream[0]) / T.stream[1] * sum(len(seg) for seg, _ in ANSWER)
    if n > 0:
        rich(c, 22, 257.33, ANSWER_RUNS, width=496, lh=1.6, alpha=lambda i: (n - i) / 2.5)

    # candidate card: spring in, confidence bar
    if (ca := P(t, T.cand, 0.25)) > 0:
        with layer(c, alpha=ca):
            c.translate(0, (1 - S(t, T.cand, 260, 26)) * 14)
            box(c, 22, 304.52, 496, 81.38, 12, bg="rgba(255,255,255,.06)", border=(1, "rgba(255,255,255,.1)"))
            x = 35 + text(c, 35, 331.89, CANDIDATE, 13.12, 600, FG)
            x += text(c, x, 331.89 - (13.12 / 3 + 1), "+", 13.12 / 1.2, 600, FG) + 8
            text(c, x, 331.2, PPM, 13.12, color=fade_color(FG, 0.7), mono=True)
            tw = measure("优先验证", 11.2832) + 16
            box(c, 505 - tw, 317.2, tw, 19, 999, bg="rgba(16,185,129,.16)")
            text(c, 513 - tw, 330.2, "优先验证", 11.2832, color="#5dc598")
            box(c, 35, 343.89, 470, 5, 3, bg="rgba(255,255,255,.1)")
            if (fw := 470 * 0.86 * P(t, T.cand + 0.1, T.bar, E.outExpo)) > 0.5:
                box(c, 35, 343.89, fw, 5, 3, shader=linear_gradient(35, 343.89, fw, 5, 90, [("#45b1f7",), ("#0056fb",)]))
            x = 35
            for ev in EVIDENCE:
                x += text(c, x, 368.89, ev, 13.12, color=MUTED) + 10


def card(c, t):
    """The shared element: prompt bar morphs into the answer card (M3 container transform), then rack-focuses away."""
    m = P(t, T.morph[0], T.morph[1], E.m3Std)
    g = {k: lerp(G0[k], G1[k], m) for k in G0}
    cIn, focusOut = P(t, 0.35, 0.6, E.outExpo), P(t, T.rack[0], T.rack[1], E.inOutCubic)
    a = 210 + t * 150  # light-chase angle
    ox, oy = g["x"] + g["w"] / 2, g["y"] + g["h"] / 2

    # halo: blurred conic glow behind the card (rasterized in its own plane, then tilted)
    if (ha := 0.75 * cIn * (1 - 0.55 * m) * (1 - focusOut)) > 0.002:
        hw, hh = g["w"] + 60, g["h"] + 60

        def halo(cv):
            with layer(cv, blur=40):
                cv.drawRRect(rrect(0, 0, hw, hh, 60), paint(shader=conic_gradient(hw / 2, hh / 2, a, HALO)))
        img = raster(hw, hh, halo, gfx.DPR * 0.5, pad=120)
        c.save()
        c.concat(css3d(ox, oy, perspective(1200), rotateX(g["rx"])))
        draw_image(c, img, g["x"] - 150, g["y"] - 150, hw + 240, hh + 240, alpha=ha)
        c.restore()

    alpha = cIn * (1 - focusOut)
    if alpha <= 0.002:
        return
    blur = (1 - cIn) * 12 + focusOut * 10
    H = css3d(ox, oy, perspective(1200), rotateX(g["rx"]), translate(-40 * focusOut), scale((0.96 + 0.04 * cIn) * (1 - 0.03 * focusOut)))

    def body(cv):
        card_shell(cv, g["w"], g["h"], g["r"], a)
        if (pa := 1 - P(t, T.morph[0], 0.17)) > 0:
            with layer(cv, alpha=pa):
                prompt(cv, t)
        if (aa := P(t, T.morph[0] + 0.3, 0.3, E.outCubic)) > 0:
            with layer(cv, alpha=aa):
                cv.translate(0, (1 - P(t, T.morph[0] + 0.3, 0.4, E.outCubic)) * 10)
                answer(cv, t)

    c.save()
    c.concat(H)
    c.translate(g["x"], g["y"])
    if blur > 0.05:  # filter in the card's own plane (CSS semantics), then tilt the result
        pad = 3 * blur + 140  # room for the drop shadow
        w, h = (max(g["w"], 540), max(g["h"], 510)) if t >= T.morph[0] + 0.3 else (g["w"], g["h"])  # answer content once the card has formed

        def blurred(cv):
            with layer(cv, blur=blur):
                body(cv)
        draw_image(c, raster(w, h, blurred, gfx.DPR * 1.05, pad), -pad, -pad, w + 2 * pad, h + 2 * pad, alpha=alpha)
    else:
        with layer(c, alpha=alpha):
            body(c)
    c.restore()


def ripple(c, t):
    rp = P(t, T.send + 0.07, 0.45, E.outCubic)
    if 0 < rp < 1:
        c.save()
        c.concat(css3d(1026, 360, perspective(1200), rotateX(16), scale(1 + rp * 1.4)))
        c.drawCircle(1026, 360, 27, paint("rgba(255,255,255,.7)", stroke=2, alpha=1 - rp))
        c.restore()


def chips(c, t, out1):
    if (a := P(t, T.type[0] + 0.45, 0.45, E.outCubic) * (1 - out1)) <= 0:
        return
    w1 = 30 + 9 + 8 + measure("m/z " + MZ, 15, mono=True) + 8 + measure("选中离子", 15)
    s2 = "● 已连接当前数据集"
    w2 = 30 + measure(s2, 15)
    x = (1280 - (w1 + 10 + w2)) / 2
    col = "rgba(255,255,255,.55)"
    with layer(c, alpha=a):
        box(c, x, 446, w1, 35, 999, border=(1, "rgba(255,255,255,.12)"))
        box(c, x + 15, 459, 9, 9, 2, shader=linear_gradient(x + 15, 459, 9, 9, 135, [("#fcffa4",), ("#f57d15",), ("#65156e",)]))
        xm = x + 32
        xm += text(c, xm, 468.5, "m/z " + MZ, 15, color=col, mono=True) + 8
        text(c, xm, 469, "选中离子", 15, color=col)
        box(c, x + w1 + 10, 446, w2, 35, 999, border=(1, "rgba(255,255,255,.12)"))
        text(c, x + w1 + 25, 469, s2, 15, color=col)


def wordmark(c, t, out1):
    w_in = P(t, 0.25, 0.5, E.outCubic)
    if (a := w_in * (1 - out1)) <= 0:
        return
    tw = measure("Harness Agent", 21, 600, ls=-0.21)
    lw = 15 * LOGO_AR
    x = (1280 - (lw + 6 + tw)) / 2
    with layer(c, alpha=a, blur=(1 - w_in) * 6, bounds=(0, 230, 1280, 320)):
        c.translate(0, (1 - w_in) * 10)
        logo(c, x, 266, 15)
        text(c, x + lw + 6, 281, "Harness Agent", 21, 600, "rgba(255,255,255,.62)", ls=-0.21)


# ================================================================ S2/S3: tilted workbench, ROI, KMeans
PW, PH = 1440, 880  # workbench plane
FIG_K = 1034 / 1000  # ion image (1000x516 viewBox) fitted into the 1034x600 canvas
FIG_Y = 110 + (600 - 516 * FIG_K) / 2
U = 1 / FIG_K  # viewBox units per CSS px
ROI_E = (690, 262, 186, 152)  # ellipse drawn with 添加: cx, cy, rx, ry
ROI_C = (742, 178, 86)  # circle drawn with 减去 (stomach)
_ROI_BOX = (ROI_E[0] - ROI_E[2] - 2, ROI_C[1] - ROI_C[2] - 2, ROI_E[0] + ROI_E[2] + 2, ROI_E[1] + ROI_E[3] + 2)  # ROI bounds
_GLOW_BOX = (_ROI_BOX[0] - 40, _ROI_BOX[1] - 40, _ROI_BOX[2] + 40, _ROI_BOX[3] + 40)  # + room for the 7px glow


def pill_row(c, x, items):
    """Image-view toolbar: pills with border unless plain; each item = (segments, chevron, plain, height)."""
    for segs, chev, plain, h in items:
        w = (0 if plain else 24) + sum(measure(s, 13, wt, mono) for s, wt, col, mono in segs) + (0.25 * 13 + 0.85 * 13 if chev else 0)
        y = 72 + (28 - h) / 2
        if not plain:
            box(c, x, y, w, h, 999, border=(1, LINE))
        tx = x + (0 if plain else 12)
        for s, wt, col, mono in segs:
            tx += text(c, tx, 90.5 if mono and h < 28 else 90, s, 13, wt, col, mono)
        if chev:
            icon(c, "chev", tx + 3.25, 80.5, 0.85 * 13, FG, alpha=0.7)
        x += w + 7


def toolbox(c, op):
    box(c, 1113, 27, 300, 826, 16, bg="#1b1d22", border=(1, LINE))
    x0, x1 = 1130, 1396
    text(c, x0, 57, "工具箱", 15, 600, FG)
    icon(c, "right", 1382.5, 44.75, 13.5, FG)
    secs = [("信息", 71, False, False), ("强度", 113, False, False), ("多离子叠加", 155, False, True), ("聚类", 197, False, False),
            ("感兴趣区域（ROI）", 239, True, False), ("区域掩膜", 439, False, False)]
    for name, y, opened, info in secs:
        c.drawRect(skia.Rect.MakeXYWH(x0, y, x1 - x0, 1), paint(LINE))
        w = text(c, x0, y + 27, name, 15, 600, FG)
        if info:
            icon(c, "info", x0 + w + 6, y + 15.5, 12, MUTED2)
        icon(c, "up" if opened else "down", 1382.5, y + 14.75, 13.5, MUTED2)
    for label, y in (("工具", 295), ("组合类型", 356)):
        w = text(c, x0, y, label, 12.9, 500, FG)
        icon(c, "info", x0 + w + 5, y - 9.16, 10.31, MUTED2)
    cw = (266 - 4 * 6) / 5
    for i, k in enumerate(["rect", "ellipse", "lasso", "poly", "collect"]):  # drawing tools, ellipse active
        x = x0 + i * (cw + 6)
        on = i == 1
        box(c, x, 307, cw, 26, 999, bg="rgba(255,255,255,.04)", border=(2 if on else 1, TBX_ACC if on else LINE))
        icon(c, k, x + (cw - 15) / 2, 312.5, 15, TBX_ACC if on else FG)
    sw = (266 - 2 * 6) / 3
    for i, k in enumerate(["添加", "减去", "相交"]):  # combine mode
        x = x0 + i * (sw + 6)
        on = i == op
        box(c, x, 368, sw, 26, 999, bg=TBX_ACC if on else "rgba(255,255,255,.04)", border=(1, TBX_ACC if on else LINE))
        text(c, x + sw / 2, 385, k, 12, 500 if on else 400, "#fff" if on else MUTED2, align="center")
    box(c, x0, 402, 266, 28, 999, border=(1, LINE))
    text(c, 1143, 420, "使用已有区域", 12, color=MUTED2)
    icon(c, "chev", 1372.81, 411.25, 10.19, MUTED2, alpha=0.7)


def plane_ui(c, op):
    """Workbench chrome (dark theme), plane-local 1440x880. The ROI figure is drawn on top of the canvas area."""
    box(c, 0, 0, PW, PH, 26, bg="#0e1014", border=(1, "rgba(255,255,255,.07)"))
    w = text(c, 27, 51, DATASET, 22, 600, FG)
    ew = measure("已完成", 13, 500) + 22
    box(c, 27 + w + 12, 31.5, ew, 24, 999, border=(1, "rgba(52,211,153,.4)"))
    text(c, 27 + w + 23, 47.5, "已完成", 13, 500, "#34d399")
    pill_row(c, 27, [
        ([("m/z ", 400, MUTED2, False), (MZ, 500, FG, True)], False, False, 28),
        ([("搜索", 500, FG, False)], False, False, 28),
        ([("容差 ±", 400, MUTED2, False)], False, True, 28),
        ([("0.0001", 400, FG, True)], False, False, 25),
        ([("Inferno", 400, FG, False)], True, False, 28),
        ([("线性", 400, FG, False)], True, False, 28),
        ([("重置", 400, FG, False)], False, False, 28),
        ([("⤓ JPG", 400, FG, False)], True, False, 28),
    ])
    box(c, 27, 110, 1034, 600, 10, bg="#050505")
    text(c, 1084, 121, "3.3", 10.5, color=MUTED2, mono=True, align="center")
    box(c, 1077, 128, 14, 564, 4, shader=linear_gradient(1077, 128, 14, 564, 0, [(col,) for col in INFERNO]))
    text(c, 1084, 707, "0", 10.5, color=MUTED2, mono=True, align="center")
    toolbox(c, op)


def zoom_pill(c):
    box(c, 957.02, 680, 91.98, 20, 8, bg="rgba(210,210,214,.85)")
    for s, x in (("−", 969.02), ("1.0x", 989.69), ("+", 1030.33)):
        text(c, x, 694, s, 11.1, color="#333", mono=True)


def _oval(cx, cy, rx, ry, p):
    """Shape dragged corner to corner: p = 0..1 of the drag. Returns (oval rect, cursor point)."""
    x0, y0 = cx - rx, cy - ry
    xc, yc = x0 + 2 * rx * p, y0 + 2 * ry * p
    return skia.Rect.MakeLTRB(x0, y0, max(x0, xc), max(y0, yc)), (xc, yc)


def _roi_mask(c, e, cut):
    """ROI = ellipse (as dragged so far) minus the circle (as far as the cut has been applied)."""
    c.drawOval(_oval(*ROI_E, e)[0], paint("#fff"))
    if cut > 0:
        c.drawCircle(*ROI_C, paint("#000", alpha=cut, blend=skia.BlendMode.kDstOut))


def glow(c, draw, box, sigma):
    """SVG glow filter (feGaussianBlur + feMerge blur, blur, SourceGraphic) for strokes in box; the soft part
    is computed at low resolution, where a 7px blur loses nothing."""
    x0, y0, x1, y1 = box
    s = gfx.DPR * 0.5 * FIG_K  # px per viewBox unit

    def soft(cv):
        cv.translate(-x0, -y0)
        with layer(cv, blur=sigma):
            draw(cv)
    img = raster(x1 - x0, y1 - y0, soft, s)
    for _ in range(2):
        draw_image(c, img, x0, y0, x1 - x0, y1 - y0)
    draw(c)


def roi_figure(c, st):
    """The animated ROI: ion image (pixelated), glowing ellipse 添加, dashed circle 减去, crosshair. viewBox units."""
    ion = image("inferno-g.png")
    full = skia.Rect.MakeWH(1000, 516)
    c.drawImageRect(ion, full, gfx.NEAREST, paint(alpha=st["dim"]))
    eb, (ex, ey) = _oval(*ROI_E, st["e"])
    if st["e"] > 0:
        with masked(c, _ROI_BOX) as mask:
            c.drawImageRect(ion, full, gfx.NEAREST, None)
            c.drawRect(full, paint(ROI, alpha=0.1 * st["eCommit"]))
            with mask():
                _roi_mask(c, st["e"], st["cut"])
    dash = skia.DashPathEffect.Make([8 * U, 6 * U], 0)
    sw = 2.6 * U

    def outline(cv):
        if st["e"] > 0 and st["eCommit"] < 1:  # dashed while dragging
            cv.drawOval(eb, paint(ROI, stroke=sw, effect=dash, alpha=1 - st["eCommit"]))
        if st["eCommit"] > 0:  # committed outline; the part inside the cut disappears
            with masked(cv, _GLOW_BOX) as mask:
                cv.drawOval(_oval(*ROI_E, 1)[0], paint(ROI, stroke=sw, alpha=st["eCommit"]))
                with mask():
                    cv.drawRect(skia.Rect(*_GLOW_BOX), paint("#fff"))
                    cv.drawCircle(*ROI_C, paint("#000", alpha=st["cut"], blend=skia.BlendMode.kDstOut))
        if st["cut"] * st["eCommit"] > 0:  # new boundary: the circle arc inside the ellipse
            cv.save()
            cv.clipPath(skia.Path().addOval(_oval(*ROI_E, 1)[0]), skia.ClipOp.kIntersect, True)
            cv.drawCircle(*ROI_C, paint(ROI, stroke=sw, alpha=st["cut"] * st["eCommit"]))
            cv.restore()
    if st["e"] > 0:
        glow(c, outline, _GLOW_BOX, 7 * U)
    cb, (cx, cy) = _oval(ROI_C[0], ROI_C[1], ROI_C[2], ROI_C[2], st["c"])
    if st["c"] > 0 and st["cut"] < 1:  # 减去 circle while dragging: pink dashed with a light fill

        def cut_draft(cv):
            with layer(cv, alpha=1 - st["cut"]):
                cv.drawOval(cb, paint(CUT, alpha=0.12))
                cv.drawOval(cb, paint(CUT, stroke=sw, effect=dash))
        glow(c, cut_draft, _GLOW_BOX, 7 * U)
    if st["cursor"] > 0:
        px, py = (cx, cy) if 0 < st["c"] < 1 else (ex, ey)
        c.save()
        c.translate(px, py)
        c.scale(U, U)
        with layer(c, alpha=st["cursor"]):
            arms = skia.Path()
            for x0, y0, x1, y1 in ((-9, 0, -16, 0), (9, 0, 16, 0), (0, -9, 0, -16), (0, 9, 0, 16)):
                arms.moveTo(x0, y0)
                arms.lineTo(x1, y1)
            for col, w, a in (("#000", 4, 0.55), ("#fff", 2, 1)):
                p = paint(col, stroke=w, alpha=a)
                p.setStrokeCap(skia.Paint.kRound_Cap)
                c.drawPath(arms, p)
            c.drawCircle(0, 0, 2.6, paint("#fff"))
            c.drawCircle(0, 0, 2.6, paint("#000", stroke=1, alpha=0.5))
        c.restore()


def kmeans_layer(c, km, hole=True):
    """KMeans colours, only inside the final ROI (ellipse, minus the circle when there was a subtraction), wiped
    open from the ellipse centre."""
    if km <= 0:
        return
    with masked(c, _ROI_BOX) as mask:
        c.drawImageRect(image("kmeans.png"), skia.Rect.MakeWH(1000, 516), gfx.NEAREST, None)
        with mask():
            c.save()
            c.clipPath(skia.Path().addCircle(ROI_E[0], ROI_E[1], km * 330), skia.ClipOp.kIntersect, True)
            _roi_mask(c, 1, 1 if hole else 0)
            c.restore()


def plane(c, t):
    """Full plane content for time t, plane-local."""
    sub = T.circ is not None  # the 减去 step (the GIF cut goes straight from the ellipse to KMeans)
    plane_ui(c, 1 if sub and t >= T.op2 else 0)
    st = dict(e=P(t, *T.ellipse), eCommit=P(t, T.roi_ok, 0.25, E.outCubic), dim=1 - 0.58 * P(t, T.roi_ok, 0.4, E.outCubic),
              c=P(t, *T.circ) if sub else 0.0, cut=P(t, T.cut_ok, T.cut_d, E.outCubic) if sub else 0.0,
              cursor=fade(t, T.ellipse[0] - 0.05, T.roi_ok + 0.02) + (fade(t, T.circ[0] - 0.05, T.cut_ok + 0.05) if sub else 0.0))
    c.save()
    c.clipRRect(rrect(27, 110, 1034, 600, 10), skia.ClipOp.kIntersect, True)
    c.translate(27, FIG_Y)
    c.scale(FIG_K, FIG_K)
    roi_figure(c, st)
    c.restore()
    zoom_pill(c)
    c.save()
    c.clipRRect(rrect(27, 110, 1034, 600, 10), skia.ClipOp.kIntersect, True)
    c.translate(27, FIG_Y)
    c.scale(FIG_K, FIG_K)
    kmeans_layer(c, P(t, T.kmeans, T.km_d, E.outCubic), hole=sub)
    c.restore()


def _soft(c, img, blur, brightness, w=PW, h=PH):
    with layer(c, blur=blur, brightness=brightness):
        draw_image(c, img, 0, 0, w, h)


def workbench(c, t, focus_out):
    """Tilted workbench with depth of field: a blurred copy behind, a sharp copy masked to the focus area,
    one light sweep; the camera trucks across it the whole time. Each part is drawn straight through the
    perspective matrix (no intermediate full-size layer)."""
    p_in, recede = P(t, T.bench, 0.8, E.outCubic), P(t, T.upload, 0.5, E.inOutCubic)  # recede as the globe takes over
    if (alpha := p_in * (1 - recede)) <= 0.002:
        return
    truck = P(t, T.bench, T.upload - T.bench, E.linear)  # the camera never stops until the workbench recedes
    br = 14 * recede  # the whole workbench blurs as it recedes; on the blurred copy it adds in quadrature
    blur = (lerp(10, 7, focus_out) ** 2 + br ** 2) ** 0.5
    sharp = focus_out > 0.002
    lo, hi = gfx.DPR * 0.5, gfx.DPR * 4 / 3  # px per unit: blurred copies / sharp copy (extra for the near edge)
    k = hi if sharp and br < 2 else lo
    surf = skia.Surface(int(PW * k), int(PH * k))
    cv = surf.getCanvas()
    cv.scale(k, k)
    plane(cv, t)
    flat = surf.makeImageSnapshot()
    spad = 3 * br
    if sharp:  # the sharp copy only shows inside the focus ellipse: bake that mask into its texture
        cv.drawRect(skia.Rect.MakeWH(PW, PH), paint(shader=radial_gradient(0.46 * PW, 0.52 * PH, 0.48 * PW, 0.52 * PH,
                                                                          [("#000", 0.45), ("transparent", 0.85)]), blend=skia.BlendMode.kDstIn))
        focused = surf.makeImageSnapshot()
        if br > 0.01:
            focused = raster(PW, PH, lambda cv_: _soft(cv_, focused, br, 1), k, spad)

    pad = 3 * blur
    soft_img = raster(PW, PH, lambda cv_: _soft(cv_, flat, blur, lerp(0.55, 0.8, focus_out)), lo, pad)

    c.save()
    c.concat(css3d(-40 + 0.5 * PW, 30 + 0.4 * PH, perspective(1500), rotateX(30), rotateZ(lerp(-12, -9.5, truck)),
                   translate(lerp(70, -60, truck), -30), scale((1.08 - 0.08 * p_in) * (1 - 0.08 * recede))))
    c.translate(-40, 30)
    with layer(c, alpha=alpha):
        draw_image(c, soft_img, -pad, -pad, PW + 2 * pad, PH + 2 * pad)
        if sharp:
            draw_image(c, focused, -spad, -spad, PW + 2 * spad, PH + 2 * spad, alpha=focus_out)
        if 0 < (sw := P(t, T.sweep[0], T.sweep[1], E.inOutSine)) < 1:  # one light sweep, screen-blended
            bx = (PW - 3 * PW) * lerp(1.10, -0.10, sw)
            g = linear_gradient(bx, 0, 3 * PW, PH, 105, [("transparent", 0.38), ("rgba(255,255,255,.10)", 0.47), ("rgba(255,255,255,.03)", 0.52), ("transparent", 0.60)])
            c.drawRRect(rrect(0, 0, PW, PH, 26), paint(shader=g, blend=skia.BlendMode.kScreen))
    c.restore()


def op_pills(c, t):
    """添加 / 减去 / 相交. The active one switches to 减去 at T.op2 with a little press."""
    on = 1 if T.op2 is not None and t >= T.op2 else 0
    x = 70
    for i, name in enumerate(("添加", "减去", "相交")):
        w = measure(name, 15) + 30
        st = (("rgba(255,92,138,.16)", "rgba(255,92,138,.75)", "#ffd0dc", "rgba(255,92,138,.35)") if i == 1 else
              ("rgba(110,168,255,.16)", "rgba(110,168,255,.8)", "#dbe8ff", "rgba(110,168,255,.35)")) if i == on else \
             ("rgba(255,255,255,.04)", "rgba(255,255,255,.16)", "rgba(255,255,255,.7)", None)
        k = 1 - 0.08 * bump(t, T.op2 - 0.02, 0.22) if i == 1 and T.op2 is not None else 1
        c.save()
        c.translate(x + w / 2, 186.5)
        c.scale(k, k)
        c.translate(-(x + w / 2), -186.5)
        box(c, x, 169, w, 35, 999, bg=st[0], border=(1, st[1]), shadow=(0, 0, 24, 0, st[3]) if st[3] else None)
        text(c, x + 15, 192, name, 15, color=st[2])
        c.restore()
        x += w + 8


TITLE_H, ROLL = 60, 63  # title line box (40px type) and how far a title travels to leave its mask (105%)
KICK = SimpleNamespace(size=22, weight=600, color="#a9c4ff", ls=0.2, y=84, top=57, h=33, roll=35)  # the caption's label line


def captions(c, t, *items):
    """Top-left captions in time order: (kicker, title, t_in, t_out[, ops]). Each slides up into its mask at t_in.
    When the next one arrives, the two roll together: the old title goes up and out while the new one comes up
    from below, always a hair apart (the kicker rolls the same way; the pills just fade). The last one lifts
    away at its t_out."""
    roll_d, fade_d, lift_d = T.cap
    swap = lambda t0: P(t, t0 - 0.05, roll_d, E.outExpo)  # 0..1 while the caption that starts at t0 takes over
    for i, (kicker, title, t_in, t_out, *ops) in enumerate(items):
        nxt = items[i + 1][2] if i + 1 < len(items) else None
        roll = swap(nxt) if nxt else 0.0
        if roll >= 1:
            continue
        a = P(t, t_in - 0.05, fade_d)
        out = 0.0 if nxt else P(t, t_out, lift_d, E.inCubic)
        if (alpha := a * (1 - out)) <= 0:
            continue
        come = (1 - swap(t_in)) if i else (1 - P(t, t_in, roll_d, E.outExpo))
        a_rest = 1 - P(t, nxt - 0.05, 0.2 * roll_d) if nxt else 1.0
        with layer(c, alpha=alpha):
            c.translate(0, -12 * out)
            c.save()  # kicker rolls in its own mask, in step with the titles
            c.clipRect(skia.Rect.MakeXYWH(70, KICK.top, measure(kicker, KICK.size, KICK.weight, ls=KICK.ls), KICK.h))
            text(c, 70, KICK.y + (come - roll) * KICK.roll, kicker, KICK.size, KICK.weight, KICK.color, ls=KICK.ls)
            c.restore()
            if ops and ops[0]:  # pills have no successor: they fade while the titles roll
                with layer(c, alpha=a_rest):
                    c.translate(0, -8 * roll)
                    op_pills(c, t)
            c.save()
            c.clipRect(skia.Rect.MakeXYWH(70, 93, measure(title, 40, 600, ls=-0.4), TITLE_H))
            text(c, 70, 137 + (come - roll) * ROLL, title, 40, 600, FG, ls=-0.4)
            c.restore()


# ================================================================ S4: compute engine uploads (100 GB) and CDN (10x faster reopen)
DATA_GB, OLD_GB, NEW_GB = 84.3, 20, 100  # the dataset size is a placeholder, see DESIGN.md
GLOBE = Three("globe", 860, 860, start=T.upload - 0.05, end=T.end + 0.4,  # three.js, web3d/globe.js, on the same clock
              upload=[T.upload + 0.3, T.cdn - 0.25], spread=T.cdn - 0.1, open=T.open, slow=T.slow, fast=T.fast)
GLOBE_C = (960, 380)  # the right column of S4: cards on the left, the globe here, for both beats


def globe_layer(c, t):
    """The 3D globe: out of focus behind the upload card, sharp for the CDN beat, gone into the end card."""
    if not GLOBE.active(t):
        return
    out = P(t, T.end - 0.2, 0.5, E.inOutCubic)
    if (alpha := P(t, T.upload + 0.05, 0.8, E.outCubic) * (1 - out)) <= 0.002:
        return
    focus = P(t, T.cdn - 0.1, 0.6, E.inOutCubic)  # rack focus: soft behind the upload card, sharp for the CDN beat
    blur, k = lerp(8, 0, focus) + 16 * out, lerp(1.1, 1.0, focus) * (1 - 0.06 * out)
    c.save()
    c.translate(*GLOBE_C)
    c.scale(k, k)
    c.translate(-430, -430)
    c.drawCircle(430, 430, 430, paint(shader=radial_gradient(430, 430, 430, 430, [("rgba(37,99,235,.22)", 0), ("transparent", 1)]), alpha=alpha))
    img = GLOBE.frame(t)
    if blur > 0.3:
        pad = 3 * blur
        soft = raster(860, 860, lambda cv: _soft(cv, img, blur, lerp(0.7, 1, focus), 860, 860), gfx.DPR * 0.5, pad)
        draw_image(c, soft, -pad, -pad, 860 + 2 * pad, 860 + 2 * pad, alpha=alpha)
    else:
        draw_image(c, img, 0, 0, 860, 860, alpha=alpha)
    c.restore()


def ok_badge(c, x, y, k=1.0):
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    c.drawCircle(0, 0, 9, paint("rgba(16,185,129,.18)"))
    icon(c, "check", -5, -5, 10, OK)
    c.restore()


def upload_card(c, t):
    """Upload dialog, left column. The limit track stretches from the old 20 GB to 100 GB, then an 84 GB file
    uploads in one go, well past the old limit (its marker flashes when the file outgrows it)."""
    a_in, a_out = P(t, T.upload + 0.2, 0.55, E.outExpo), P(t, T.cdn - 0.1, 0.45, E.inOutCubic)
    if (alpha := P(t, T.upload + 0.2, 0.25) * (1 - a_out)) <= 0.002:
        return
    x, y, w, h = 70, 236, 600, 282
    stretch, up = P(t, *T.stretch, E.outExpo), P(t, *T.up, E.inOutSine)
    done = t >= sum(T.up)
    used = DATA_GB * up
    with layer(c, alpha=alpha, blur=(1 - a_in) * 10 + a_out * 12, bounds=(x - 140, y - 120, x + w + 140, y + h + 160)):
        c.translate(x - 50 * a_out, y + (1 - a_in) * 24)
        card_shell(c, w, h, 20, 210 + t * 150)
        icon(c, "upload", 22, 17, 17, FG)
        text(c, 48, 31, "上传数据集", 16, 600, FG)
        pw = measure("计算引擎", 12) + 20
        box(c, w - 56 - pw, 15, pw, 22, 999, border=(1, "rgba(255,255,255,.14)"))
        text(c, w - 46 - pw, 30.5, "计算引擎", 12, color=MUTED)
        icon(c, "close", w - 42, 18, 16, MUTED)
        c.drawRect(skia.Rect.MakeXYWH(0, 52, w, 1), paint("rgba(255,255,255,.08)"))
        rows = [(f"{DATASET}.imzML", "2.1 MB", None, T.upload + T.rows), (f"{DATASET}.ibd", f"{used:.1f} GB / {DATA_GB} GB", up, T.upload + T.rows + 0.08)]
        for i, (name, size, prog, tr) in enumerate(rows):
            if (ra := P(t, tr, 0.3, E.outCubic)) <= 0:
                continue
            yr = 70 + 56 * i
            with layer(c, alpha=ra):
                c.translate(0, (1 - ra) * 6)
                icon(c, "file", 22, yr + 1, 18, MUTED)
                text(c, 52, yr + 15, name, 14, color=FG)
                text(c, 52, yr + 33, size, 12, color=MUTED, mono=prog is not None)
                if prog is None or done:
                    ok_badge(c, w - 34, yr + 10, 1 if prog is None else 0.6 + 0.4 * S(t, sum(T.up), 400, 22))
                else:
                    text(c, w - 22, yr + 15, f"{prog * 100:.0f}%", 13, color=FG, mono=True, align="right")
                if prog is not None:
                    box(c, 52, yr + 42, w - 74, 4, 2, bg="rgba(255,255,255,.08)")
                    if prog > 0:
                        fw = (w - 74) * prog
                        box(c, 52, yr + 42, fw, 4, 2, shader=linear_gradient(52, 0, fw, 1, 90, [("#45b1f7",), ("#0056fb",)]))
        # the limit itself: the track grows 5x; the old limit stays behind as a dashed marker
        yl, xl, W = 196, 22, w - 44
        limit = lerp(OLD_GB, NEW_GB, stretch)
        text(c, xl, yl + 12, "单次上传上限", 12, color=MUTED)
        text(c, xl + W, yl + 12, f"{used:.1f} GB / {round(limit)} GB", 13, color=FG, mono=True, align="right")
        box(c, xl, yl + 24, W * limit / NEW_GB, 10, 5, bg="rgba(255,255,255,.08)", border=(1, fade_color(ACC, 0.5 * (1 - stretch) + 0.2)))
        if used > 0:
            fw = W * used / NEW_GB
            box(c, xl, yl + 24, fw, 10, 5, shader=linear_gradient(xl, 0, fw, 1, 90, [("#22d3ee",), ("#3b82f6",)]),
                shadow=(0, 0, 14, 0, "rgba(59,130,246,.55)"))
        f, old = used / NEW_GB, OLD_GB / NEW_GB
        flash = 0.0 if f < old else math.exp(-(f - old) * 12)  # the file just outgrew the old limit
        mx = xl + W * old
        c.drawLine(mx, yl + 18, mx, yl + 40, paint(fade_color("#ffffff", 0.45 + 0.55 * flash), stroke=1.2, effect=skia.DashPathEffect.Make([3, 3], 0)))
        text(c, mx, yl + 58, f"原上限 {OLD_GB} GB", 11, color=MUTED if flash < 0.5 else FG, align="center")
        if stretch > 0:
            text(c, xl + W, yl + 58, f"新上限 {NEW_GB} GB", 11, 500, fade_color(ACC, stretch), align="right")


def speed_card(c, t):
    """Opening the same dataset twice, left column. Both bars grow at the same speed; the CDN one is done after a
    tenth of the time (matching the two arcs on the globe)."""
    a_in, a_out = P(t, T.cdn + T.card2, 0.5, E.outExpo), P(t, T.end - 0.2, 0.4, E.inOutCubic)
    if (alpha := P(t, T.cdn + T.card2, 0.25) * (1 - a_out)) <= 0.002:
        return
    x, y, w, h = 70, 404, 600, 170
    bw_ = w - 40  # bar length
    with layer(c, alpha=alpha, blur=(1 - a_in) * 8 + a_out * 10, bounds=(x - 120, y - 100, x + w + 120, y + h + 140)):
        c.translate(x, y + (1 - a_in) * 20)
        card_shell(c, w, h, 18, 210 + t * 150)
        icon(c, "zap", 20, 16, 16, ACC)
        text(c, 44, 29, "打开同一个数据集", 14, 600, FG)
        prog = clamp((t - T.open) / T.slow)
        rows = [("首次打开", "从源站加载", prog, ("#c4b5fd", "#7c3aed")), ("再次打开", "CDN 边缘缓存", min(prog, T.fast / T.slow), ("#67e8f9", "#2563eb"))]
        for i, (label, sub, frac, (c0, c1)) in enumerate(rows):
            yr = 52 + 54 * i
            wl = text(c, 20, yr + 15, label, 13, 500, FG)
            text(c, 20 + wl + 8, yr + 15, sub, 12, color=MUTED)
            box(c, 20, yr + 26, bw_, 8, 4, bg="rgba(255,255,255,.07)")
            if frac > 0:
                box(c, 20, yr + 26, bw_ * frac, 8, 4, shader=linear_gradient(20, 0, bw_ * frac, 1, 90, [(c0,), (c1,)]))
        pop = T.open + T.fast + 0.02
        if (b := P(t, pop, 0.2)) > 0:  # the badge pops where the CDN bar stopped
            k, tw = 0.7 + 0.3 * S(t, pop, 300, 18), measure("快 10 倍", 12, 600) + 18
            c.save()
            c.translate(20 + bw_ * T.fast / T.slow + 10 + tw / 2, 106 + 30)
            c.scale(k, k)
            box(c, -tw / 2, -11, tw, 22, 999, bg="rgba(34,211,238,.16)", border=(1, "rgba(34,211,238,.7)"), alpha=b,
                shadow=(0, 0, 18, 0, "rgba(34,211,238,.35)"))
            text(c, -tw / 2 + 9, 4.5, "快 10 倍", 12, 600, fade_color("#a5f3fc", b))
            c.restore()


# ================================================================ S5: end card
STATS_Y = 464.22


def end_card(c, t):
    B = SimpleNamespace(**T.build)  # end card timings, every offset from the start of the card
    if (a := P(t, T.end, 0.2)) <= 0:
        return
    push = 1 + 0.02 * P(t, T.end + 0.45, T.duration - T.end - 0.45, E.inOutSine)
    with layer(c, alpha=a):
        c.translate(640, 360)
        c.scale(push, push)
        c.translate(-640, -360)
        # logo resolves from blur
        lg = P(t, T.end + B.logo, 0.6, E.outExpo)
        if lg > 0:
            k = 1.06 - 0.06 * lg
            with layer(c, alpha=lg, blur=(1 - lg) * 10, bounds=(520, 140, 760, 260)):
                c.translate(640, 205.28)
                c.scale(k, k)
                logo(c, -44 * LOGO_AR / 2, -25.5, 44)
        # V0.8: per-character mask slide-up with a white -> blue vertical gradient
        size, ls = 172, -0.045 * 172
        chars = "V0.8"
        widths = [measure(ch, size, 600, ls=ls) for ch in chars]
        vw = sum(widths) + 2 * 0.04 * size
        vx, vy, vh = (1280 - vw) / 2, 248.78, 1.02 * size
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(vx, vy, vw, vh))
        x = vx + 0.04 * size
        for i, (ch, w) in enumerate(zip(chars, widths)):  # background-clip: text = a gradient shader on the glyphs
            dy = (1 - P(t, T.end + B.ver + i * B.ver_i, B.ver_d, E.outExpo)) * 1.05 * vh
            if dy < vh:
                grad = linear_gradient(0, vy + dy, 1, vh, 180, [("#ffffff", 0.3), ("#a9c4ff", 1)])
                text(c, x, 396.78 + dy, ch, size, 600, ls=ls, paint=paint(shader=grad))
            x += w
        if (sa := P(t, T.end + B.sweep - 0.05, 0.1)) > 0:  # one light sweep across the glyphs
            bw = 2.5 * vw
            bx = vx + (vw - bw) * lerp(1.03, -0.03, P(t, T.end + B.sweep, B.sweep_d, E.inOutSine))
            band = linear_gradient(bx, vy, bw, vh, 100, [("transparent", 0.44), ("rgba(255,255,255,.95)", 0.5), ("transparent", 0.56)])
            text(c, vx + 0.04 * size, 396.78, chars, size, 600, ls=ls, paint=paint(shader=band, alpha=sa))
        c.restore()
        # stats: staggered in, numbers roll (the row re-centres as digits are added)
        gb = round(lerp(OLD_GB, NEW_GB, P(t, T.end + B.gb, B.roll, E.outExpo)))
        x10 = round(lerp(1, 10, P(t, T.end + B.x10, B.roll, E.outExpo)))
        cols = [("AI Agent", "全新上线"), (f"{gb} GB", "上传上限"), (f"{x10}×", "缓存打开提速")]
        inner = [max(measure(b, 34, 600, ls=-0.68), measure(s, 15)) for b, s in cols]
        total = sum(inner) + 68 * 3 + 2
        x = (1280 - total) / 2
        for i, ((b, s), iw) in enumerate(zip(cols, inner)):
            p = P(t, T.end + B.stats + i * B.stats_i, B.stats_d, E.outCubic)
            if p > 0:
                with layer(c, alpha=p):
                    c.translate(0, (1 - p) * 10)
                    if i:
                        c.drawRect(skia.Rect.MakeXYWH(x, STATS_Y, 1, 76), paint("rgba(255,255,255,.14)"))
                    cx = x + (1 if i else 0) + 34 + iw / 2
                    text(c, cx, STATS_Y + 37, b, 34, 600, FG, ls=-0.68, align="center")
                    text(c, cx, STATS_Y + 69, s, 15, color="rgba(255,255,255,.55)", align="center")
            x += iw + 68 + (1 if i else 0)


# ================================================================ atmosphere (static layers are rasterized once per process)


def blurred_image(name, w, cx, cy, rot, blur, sat):
    """Blurred, saturated, rotated copy of an asset over the stage: the out-of-focus ion light behind S1 and S4."""
    def draw(cv):
        img = image(name)
        h = w * img.height() / img.width()
        with layer(cv, blur=blur, saturate=sat):
            cv.translate(cx, cy)
            cv.rotate(rot)
            draw_image(cv, img, -w / 2, -h / 2, w, h)
    return once(("blurred", name, w, cx, cy, rot, blur, sat), 1280, 720, draw)


GLOWS = {  # radial glows: cx, cy, rx, ry, colour, fade-out stop (CSS lists the top one first, so draw in reverse)
    1: [(896, 288, 448, 252, "rgba(124,58,237,.14)", 0.7), (640, 374.4, 640, 324, "rgba(37,99,235,.32)", 0.72)],
    2: [(1024, 201.6, 512, 324, "rgba(124,58,237,.18)", 0.7), (409.6, 417.6, 704, 396, "rgba(37,99,235,.30)", 0.7)],
}


def glows(c, a1, a2):
    for k, a in ((1, a1), (2, a2)):
        if a > 0:
            def draw(cv, spec=GLOWS[k]):
                for cx, cy, rx, ry, col, stop in spec:
                    cv.drawPaint(paint(shader=radial_gradient(cx, cy, rx, ry, [(col, 0), ("transparent", stop)])))
            draw_image(c, once(("glow", k), 1280, 720, draw), 0, 0, 1280, 720, alpha=a)


def grain_and_vignette(c, t):
    if T.grain:  # living grain: new offset 24 times a second, overlay-blended (off in the GIF cut)
        g = int(t * 24)
        m = skia.Matrix.MakeAll(1 / gfx.DPR, 0, hash01(g) * 220, 0, 1 / gfx.DPR, hash01(g + 7) * 220, 0, 0, 1)
        grain = noise_tile(scale=gfx.DPR).makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat, gfx.NEAREST, m)
        c.drawPaint(paint(shader=grain, alpha=0.09, blend=skia.BlendMode.kOverlay))
    vignette = once("vignette", 1280, 720, lambda cv: cv.drawPaint(paint(
        shader=radial_gradient(640, 360, 1536, 648, [("transparent", 0.55), ("rgba(0,0,0,.7)", 1)]))))
    draw_image(c, vignette, 0, 0, 1280, 720)


# ================================================================ frame


def frame(c, t):
    c.clear(gfx.color(BG))
    s_in, to_s2 = P(t, 0, 0.8, E.outCubic), P(t, T.morph[0], 0.7, E.inOutCubic)
    glows(c, s_in * (1 - to_s2), to_s2 * (1 - 0.5 * P(t, T.end - 0.25, 0.6)))
    if (a := 0.16 * s_in * (1 - P(t, T.morph[0] - 0.05, 0.5))) > 0:
        draw_image(c, blurred_image("inferno-g.png", 1500, 640, 360, -8, 26, 1.2), 0, 0, 1280, 720, alpha=a)

    focus_out = P(t, T.rack[0], T.rack[1], E.inOutCubic)
    workbench(c, t, focus_out)
    globe_layer(c, t)
    out1 = P(t, T.morph[0] - 0.07, 0.22, E.outCubic)
    wordmark(c, t, out1)
    ripple(c, t)
    chips(c, t, out1)

    captions(c, t,  # S3 on the workbench
             ("ROI 构建更灵活", "任意形状，自由组合", T.rack[0] + 0.25, T.kmeans - 0.05, True),
             ("KMeans 更灵活", "ROI 内聚类分析", T.kmeans + 0.1, T.upload - 0.05))
    upload_card(c, t)
    speed_card(c, t)
    captions(c, t,  # S4 on the globe
             ("计算引擎", f"上传上限提升到 {NEW_GB} GB", T.upload + 0.27, T.cdn - 0.1),
             ("引入 CDN 加速", "再次打开快 10 倍", T.cdn + 0.1, T.end - 0.2))

    if (a := 0.3 * P(t, T.end - 0.05, 0.7, E.outCubic)) > 0:
        draw_image(c, blurred_image("inferno-g.png", 1300, 640, 374.4, 0, 60, 1.3), 0, 0, 1280, 720, alpha=a)
    end_card(c, t)
    grain_and_vignette(c, t)
    card(c, t)  # halo + card sit above everything (z-index 4/5 in the design)


def use_cut(name):
    """Switch to another cut of the same pictures. The CLI calls this right after loading the scene, in every
    process that renders (`motion render|still|gif --cut NAME`)."""
    global T, DURATION
    T = SimpleNamespace(**CUTS[name])
    DURATION = T.duration
    GLOBE.start, GLOBE.end = T.upload - 0.05, T.end + 0.4
    GLOBE.params.update(upload=[T.upload + 0.3, T.cdn - 0.25], spread=T.cdn - 0.1, open=T.open, slow=T.slow, fast=T.fast)
