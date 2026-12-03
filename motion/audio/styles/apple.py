"""Apple Keynote 暗色专业乐队配乐风格组件：重低音指弹电贝斯独奏主线 + 紧致原声架子鼓 + 暗色闷音吉他 + 玫瑰木马林巴 + 低调电钢 Rhodes。

风格指南：.claude/skills/motion-film/audio-styles/apple.md。

核心铁律：
  1. 克制、沉稳、有份量的暗色专业质感（不轻浮、不堆砌厚重管弦、不加冗余清音吉他扫弦）：以**厚重指弹电贝斯（下潜至 D1/F1/G1 低八度支撑 + 独奏主线）+ 扎实原声架子鼓**为绝对核心；
  2. 全片严格锁在一条永不断拍的全局节拍网格（grid_origin=0.0）上；
  3. 左声道暗色中低区马林巴与右声道闷音吉他错峰接力、克制点缀，绝不抢戏或显得轻飘；
  4. 段落靠小调和声推进（Dm9 → Bbmaj7 → Gm9 / Dm9 → Cadd9 → Bbmaj7）、原声鼓低通鼓过门与贝斯密度加减自然过渡；
  5. 只在最终落版前留 1 拍干脆收鼓呼吸，落深沉通透的 D1+D2 贝斯长音与 Dm9 和弦。
"""
from __future__ import annotations

import math

from ..score import Note, Sfx, Track, chord_notes, note_midi

DEFAULT_BPM = 120.0
DEFAULT_KEY = "D小调"

# 沉稳克制的暗色小调和弦把位（偏中低区，不飘不甜）
CHORDS = {
    "Dm9":     ("D3", "F3", "A3", "C4", "E4"),
    "Dm7":     ("D3", "F3", "A3", "C4"),
    "Bbmaj7":  ("Bb2", "D3", "F3", "A3"),
    "Bbmaj9":  ("Bb2", "D3", "F3", "C4"),
    "Fmaj7":   ("F2", "C3", "E3", "A3"),
    "Fmaj9":   ("F2", "C3", "G3", "A3"),
    "Cadd9":   ("C3", "G3", "D4", "E4"),
    "C":       ("C3", "G3", "C4", "E4"),
    "Gm9":     ("G2", "Bb2", "D3", "F3", "A3"),
    "A7sus4":  ("A2", "D3", "E3", "G3"),
    "A":       ("A2", "E3", "A3", "C#4"),
    "Dadd9":   ("D3", "A3", "E4", "F#4"),
}

# 每个和弦的中低木质/闷音内音（稳重不刺耳，100% 和谐）
CHORD_TONES = {
    "Dm9":     ("D4", "F4", "A4", "C5"),
    "Dm7":     ("D4", "F4", "A4", "C5"),
    "Bbmaj7":  ("D4", "F4", "A4", "Bb4"),
    "Bbmaj9":  ("C4", "D4", "F4", "A4"),
    "Fmaj7":   ("C4", "E4", "F4", "A4"),
    "Fmaj9":   ("C4", "F4", "G4", "A4"),
    "Cadd9":   ("C4", "D4", "E4", "G4"),
    "Gm9":     ("D4", "F4", "G4", "A4"),
    "A7sus4":  ("D4", "E4", "G4", "A4"),
    "Dadd9":   ("D4", "E4", "F#4", "A4"),
}


def make_tracks() -> dict[str, Track]:
    """Heavy, sleek Apple Pro 6-track setup: Heavy Finger Bass lead, Dark Muted Guitar, Punchy Drums, Rosewood Marimba, Dark Rhodes, SFX."""
    tracks = [
        Track("bass",    "贝斯 Bass",    "#eab308", kind="midi",  program=33, gain_db=3.4,  pan=0.0,   reverb=0.06, hp_hz=30,  lp_hz=1650),
        Track("muted",   "闷音吉他",     "#a855f7", kind="midi",  program=28, gain_db=-3.4, pan=0.24,  reverb=0.14, hp_hz=180, lp_hz=4800, marker_style="dots"),
        Track("drums",   "架子鼓 Drums", "#22c55e", kind="drums", program=0,  gain_db=-0.8, pan=0.02,  reverb=0.16, hp_hz=32,  lp_hz=11000, marker_style="ticks"),
        Track("marimba", "马林巴",       "#f43f5e", kind="midi",  program=12, gain_db=-3.8, pan=-0.22, reverb=0.20, hp_hz=180, lp_hz=5600, marker_style="dots"),
        Track("rhodes",  "电钢 Rhodes",  "#06b6d4", kind="midi",  program=4,  gain_db=-5.2, pan=-0.06, reverb=0.34, hp_hz=130, lp_hz=3800),
        Track("sfx",     "拟音 SFX",     "#64748b", kind="sfx",   program=0,  gain_db=-8.5, pan=0.0,   reverb=0.14, hp_hz=55,  lp_hz=10800),
    ]
    return {t.id: t for t in tracks}


# ---------------------------------------------------------------- 厚重贝斯独奏动机（低沉抓耳、不轻飘，开场瞬间立住分量）
def bass_solo(t0: float, t1: float, root: str = "D2", bpm: float = 120.0,
              minor: bool = True, grid_origin: float = 0.0) -> list[Note]:
    """Deep, grounded, weighty electric bass solo riff locked to the global 8th-note grid.

    Stays in the muscular low register with sub-octave reinforcement on the downbeat
    (e.g. D1+D2, C2, A1, F2) — serious, sleek Apple Pro gravitas rather than bouncy pop.
    """
    eighth = (60.0 / bpm) / 2.0
    r = note_midi(root)
    sub = r - 12 if r >= 36 else None
    low_fifth = r - 5               # A1 under D2 (grounded & heavy!)
    low_b7 = r - (2 if minor else 1)  # C2 under D2
    third = r + (3 if minor else 4)   # F2 under D2
    fifth = r + 7                     # A2 under D2

    k0 = math.ceil((t0 - grid_origin - 1e-6) / eighth)
    k1 = math.floor((t1 - grid_origin - 0.02) / eighth)
    out: list[Note] = []
    for k in range(k0, k1 + 1):
        t = grid_origin + k * eighth
        pos = k % 8
        rem = t1 - t
        if pos == 0:
            out.append(Note(r, t, min(eighth * 2.5, rem), vel=106))
            if sub is not None:
                out.append(Note(sub, t, min(eighth * 2.5, rem), vel=96))
        elif pos == 3:
            out.append(Note(low_b7, t, min(eighth * 1.4, rem), vel=94))
        elif pos == 5:
            out.append(Note(low_fifth, t, min(eighth * 1.1, rem), vel=92))
        elif pos == 6:
            out.append(Note(r, t, min(eighth * 0.95, rem), vel=98))
            if sub is not None:
                out.append(Note(sub, t, min(eighth * 0.95, rem), vel=84))
        elif pos == 7:
            out.append(Note(third if (k // 8) % 2 == 0 else fifth, t, min(eighth * 0.9, rem), vel=86))
    return out


# ---------------------------------------------------------------- 暗色闷音切分吉他（克制紧凑、不刺耳，衬托重贝斯）
def muted_funk(progression: list[tuple[str, float, float]], bpm: float = 120.0,
               subdiv: float = 0.5, vel: int = 72, grid_origin: float = 0.0) -> list[Note]:
    """Tight, darker palm-muted syncopated guitar locked to the global beat grid."""
    dt = (60.0 / bpm) * subdiv
    out: list[Note] = []
    # Controlled dark syncopation (fewer notes, more pocket space)
    mask_8 = (1, 0, 0, 1, 0, 1, 0, 0)
    mask_16 = (1, 0, 1, 0, 0, 1, 0, 1, 1, 0, 0, 1, 0, 1, 0, 0)
    mask = mask_16 if subdiv <= 0.3 else mask_8
    for cname, t0, t1 in progression:
        tones = [note_midi(p) - 12 for p in CHORD_TONES[cname]]  # Lower darker guitar register (D3–C4)
        k0 = math.ceil((t0 - grid_origin - 1e-6) / dt)
        k1 = math.floor((t1 - grid_origin - 0.02) / dt)
        for k in range(k0, k1 + 1):
            if not mask[k % len(mask)]:
                continue
            t = grid_origin + k * dt
            v = vel + (6 if k % 4 == 0 else (-6 if k % 2 == 1 else 0))
            out.append(Note(tones[k % 3], t, min(0.11, dt * 0.52), vel=max(38, min(108, v))))
            if k % 8 == 3:
                out.append(Note(tones[(k + 1) % 4], t, min(0.10, dt * 0.50), vel=max(34, min(100, v - 8))))
    return out


# ---------------------------------------------------------------- 厚重律动指弹电贝斯（重低音核心主线：下潜低八度 + 沉稳推进）
def groovy_bass(progression: list[tuple[str, float, float]], bpm: float = 120.0,
                intensity: str = "mid", grid_origin: float = 0.0) -> list[Note]:
    """Heavy, grounded fingerstyle electric bass carrying the track weight & groove.

    Anchors downbeats with deep sub-octave reinforcement (down to D1/E1/F1) and keeps
    movement muscular in the low register rather than bouncy high-octave disco leaps.
    """
    eighth = (60.0 / bpm) / 2.0
    out: list[Note] = []
    for root_name, t0, t1 in progression:
        r = note_midi(root_name)
        sub = r - 12 if r >= 36 else None   # C2->C1, D2->D1, F2->F1 get deep sub weight
        low_fifth = r - 5 if r >= 33 else r + 7
        fifth = r + 7
        k0 = math.ceil((t0 - grid_origin - 1e-6) / eighth)
        k1 = math.floor((t1 - grid_origin - 0.02) / eighth)
        for k in range(k0, k1 + 1):
            t = grid_origin + k * eighth
            pos = k % 8
            bar_idx = k // 8
            rem = t1 - t
            if intensity == "light":
                # Heavy deliberate low pocket: sustained root + solid syncopated low push
                if pos == 0:
                    out.append(Note(r, t, min(eighth * 2.9, rem), vel=104))
                    if sub is not None:
                        out.append(Note(sub, t, min(eighth * 2.9, rem), vel=94))
                elif pos == 3:
                    out.append(Note(r, t, min(eighth * 2.6, rem), vel=96))
                    if sub is not None:
                        out.append(Note(sub, t, min(eighth * 2.6, rem), vel=84))
                elif pos == 6:
                    out.append(Note(low_fifth, t, min(eighth * 1.8, rem), vel=90))
            elif intensity == "mid":
                # Muscular kick-locked riff: heavy sub downbeat + syncopated double hit + low fifth turnaround
                if pos == 0:
                    out.append(Note(r, t, min(eighth * 2.3, rem), vel=108))
                    if sub is not None:
                        out.append(Note(sub, t, min(eighth * 2.3, rem), vel=98))
                elif pos == 3:
                    out.append(Note(r, t, min(eighth * 1.5, rem), vel=100))
                    if sub is not None:
                        out.append(Note(sub, t, min(eighth * 1.3, rem), vel=86))
                elif pos == 5:
                    out.append(Note(fifth if bar_idx % 2 == 1 else low_fifth, t, min(eighth * 0.95, rem), vel=90))
                elif pos == 6:
                    out.append(Note(r, t, min(eighth * 1.1, rem), vel=96))
                elif pos == 7:
                    out.append(Note(low_fifth, t, min(eighth * 0.85, rem), vel=86))
            else:  # "drive": heavyweight pushing low-end engine for 100GB / CDN climax
                if pos in (0, 3, 6):
                    v = 112 if pos == 0 else (104 if pos == 3 else 100)
                    out.append(Note(r, t, min(eighth * 1.45, rem), vel=v))
                    if sub is not None and pos in (0, 3):
                        out.append(Note(sub, t, min(eighth * 1.45, rem), vel=v - 10))
                elif pos == 2:
                    out.append(Note(r, t, min(eighth * 0.85, rem), vel=88))
                elif pos == 5:
                    out.append(Note(fifth, t, min(eighth * 0.9, rem), vel=92))
                elif pos == 7:
                    out.append(Note(low_fifth, t, min(eighth * 0.85, rem), vel=90))
    return out


# ---------------------------------------------------------------- 扎实原声架子鼓（重底鼓 + 干脆军鼓 + 落地通鼓暗色驱动 + 自然过门）
def drum_kit(t0: float, t1: float, bpm: float = 120.0, intensity: str = "mid",
             grid_origin: float = 0.0, crash_in: bool = False, fill_out: bool = False) -> list[Note]:
    """Deep, punchy Acoustic Drum Kit (GM Channel 9) strictly locked to the global beat grid."""
    eighth = (60.0 / bpm) / 2.0
    k0 = math.ceil((t0 - grid_origin - 1e-6) / eighth)
    k1 = math.floor((t1 - grid_origin - 0.02) / eighth)
    out: list[Note] = []

    if crash_in and k0 <= k1:
        out.append(Note(49, grid_origin + k0 * eighth, 0.9, vel=62 if intensity == "mid" else 74))

    for k in range(k0, k1 + 1):
        t = grid_origin + k * eighth
        pos = k % 8
        near_end = fill_out and (k >= k1 - 3)

        # Deep tom/snare transition fill (heavier low-tom emphasis)
        if near_end:
            step = k - (k1 - 3)
            if step == 0:
                out.append(Note(38, t, 0.14, vel=84))
            elif step == 1:
                out.append(Note(45, t, 0.15, vel=82))   # low-mid tom
            elif step == 2:
                out.append(Note(41, t, 0.16, vel=88))   # deep floor tom
                out.append(Note(36, t, 0.16, vel=86))
            elif step == 3:
                out.append(Note(38, t, 0.15, vel=94))
                out.append(Note(41, t, 0.16, vel=84))
            continue

        # Heavy Kick drum (36)
        if intensity == "light":
            if pos in (0, 3):
                out.append(Note(36, t, 0.18, vel=88 if pos == 0 else 74))
        elif intensity == "mid":
            if pos in (0, 3):
                out.append(Note(36, t, 0.18, vel=100 if pos == 0 else 86))
            if pos == 6 and ((k // 8) % 2 == 1):
                out.append(Note(36, t, 0.18, vel=82))
        else:  # "drive"
            if pos in (0, 3, 6):
                out.append(Note(36, t, 0.18, vel=108 if pos == 0 else 92))

        # Backbeat: tight cross-stick (37) in light, weighty snare (38) in mid/drive
        if pos in (2, 6):
            if intensity == "light":
                out.append(Note(37, t, 0.12, vel=72))
            else:
                out.append(Note(38, t, 0.15, vel=92 if intensity == "mid" else 98))
        # Subtle deep floor tom (41) pocket accent instead of bubbly cymbal chatter
        if intensity == "mid" and pos == 7:
            out.append(Note(41, t, 0.16, vel=66))
        elif intensity == "drive" and pos in (4, 7):
            out.append(Note(41, t, 0.16, vel=72))

        # Controlled dark hi-hat (42) & restrained ride (51)
        if intensity == "light":
            if pos % 2 == 0:  # quarter-note tight closed hat — composed, never hurried
                out.append(Note(42, t, 0.09, vel=46))
        elif intensity == "mid":
            hv = 56 if pos % 2 == 0 else 36
            out.append(Note(42, t, 0.09, vel=hv))
        else:  # "drive"
            out.append(Note(42, t, 0.09, vel=62 if pos % 2 == 0 else 44))
            if pos % 2 == 0:
                out.append(Note(51, t, 0.22, vel=50))
    return out


# ---------------------------------------------------------------- 暗色玫瑰木马林巴（中低木质精密脉冲，沉稳不轻快）
def chord_marimba(progression: list[tuple[str, float, float]], bpm: float = 120.0,
                  subdiv: float = 0.5, vel: int = 68, grid_origin: float = 0.0,
                  pattern: str = "pulse") -> list[Note]:
    """Warm, dark rosewood marimba precision pulse in the mid register (C4–C5).

    Keeps the tactile wooden Apple character without sounding bubbly or overly bright.
    pattern:
      - "pulse" (or "sparkle"): sleek 3-3-2 precision wooden pulse with generous space
      - "sprint": taut 16th-note precision drive for speed/CDN acceleration
    """
    dt = (60.0 / bpm) * subdiv
    out: list[Note] = []
    mask = (1, 0, 0, 1, 0, 0, 1, 0) if pattern != "sprint" else (1, 0, 1, 1, 0, 1, 0, 1)
    order = (0, 2, 1, 0, 2, 3, 1, 2)
    for cname, t0, t1 in progression:
        raw = [note_midi(p) for p in CHORD_TONES[cname]]
        # Keep in warm dark rosewood mid-register (C4=60 .. C5=72)
        wood = [m - 12 if m > 72 else (m + 12 if m < 60 else m) for m in raw]
        k0 = math.ceil((t0 - grid_origin - 1e-6) / dt)
        k1 = math.floor((t1 - grid_origin - 0.02) / dt)
        for k in range(k0, k1 + 1):
            if not mask[k % len(mask)]:
                continue
            t = grid_origin + k * dt
            m = wood[order[k % len(order)] % len(wood)]
            v = vel + (6 if k % 4 == 0 else -6)
            out.append(Note(m, t, min(0.16, dt * 0.72), vel=max(36, min(102, v))))
    return out


# ---------------------------------------------------------------- 低调暗色电钢 Rhodes（温暖薄衬，衬托小调高级氛围）
def rhodes_pad(t0: float, dur: float, chord_name: str, vel: int = 54) -> list[Note]:
    """Warm dark translucent Rhodes electric piano pad."""
    voices = CHORDS[chord_name]
    return chord_notes(voices, t0, max(0.25, dur - 0.03), vel=vel, strum=0.016)


def typing_sfx(t0: float, per_char: float, n_chars: int, gain: float = 0.40) -> list[Sfx]:
    """Subtle matte mechanical key-tap ticks synced to A.typewriter."""
    out = []
    for i in range(n_chars):
        pitch = 0.90 + ((i * 7) % 5) * 0.025
        g = gain * (0.82 + ((i * 3) % 4) * 0.08)
        out.append(Sfx("key_tap", t0 + i * per_char, gain=g, pitch=pitch, pan=-0.06 + (i % 3) * 0.06))
    return out
