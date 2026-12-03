"""Hybrid audio synthesizer: FluidSynth + SoundFont real-sample rendering, tactile DSP SFX, and NumPy/SciPy fallback.

All rendering is 100% deterministic (seeded PRNGs, fixed DSP parameters).
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import wave

import numpy as np
from scipy.signal import butter, sosfilt

from .. import gfx
from .score import Note, Score, Sfx, Track, write_midi

SOUNDFONT_DIRS = [
    gfx.ASSETS / "soundfonts",
    pathlib.Path("/opt/homebrew/share/soundfonts"),
    pathlib.Path("/usr/local/share/soundfonts"),
    pathlib.Path("/usr/share/sounds/sf2"),
]


def find_fluidsynth() -> str | None:
    if os.environ.get("MOTION_FLUIDSYNTH"):
        return os.environ["MOTION_FLUIDSYNTH"]
    return shutil.which("fluidsynth") or (
        "/opt/homebrew/bin/fluidsynth" if pathlib.Path("/opt/homebrew/bin/fluidsynth").exists() else None
    )


def find_soundfont() -> pathlib.Path | None:
    if env := os.environ.get("MOTION_SOUNDFONT"):
        p = pathlib.Path(env)
        if p.exists():
            return p
    candidates: list[pathlib.Path] = []
    for d in SOUNDFONT_DIRS:
        if d.exists():
            candidates.extend(sorted(d.glob("*.sf2")))
            candidates.extend(sorted(d.glob("*.sf3")))
    # Prefer GeneralUser-GS or FluidR3 if multiple exist
    for key in ("generaluser", "fluidr3", "musescore"):
        for c in candidates:
            if key in c.name.lower():
                return c
    return candidates[0] if candidates else None


def _read_wav_stereo(path: pathlib.Path, target_len: int) -> np.ndarray:
    """Read a 16-bit PCM WAV rendered by FluidSynth into float32 (target_len, 2)."""
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        x = np.where(x & 0x800000, x - 0x1000000, x)
        data = x.astype(np.float32) / 8388608.0
    else:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    data = data.reshape(-1, ch)
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    elif ch > 2:
        data = data[:, :2]
    out = np.zeros((target_len, 2), dtype=np.float32)
    n = min(target_len, len(data))
    out[:n] = data[:n]
    return out


def _render_fluidsynth_track(track: Track, score: Score, fs_bin: str, sf2: pathlib.Path,
                             n_samples: int) -> np.ndarray:
    notes = track.all_notes()
    if not notes:
        return np.zeros((n_samples, 2), dtype=np.float32)
    with tempfile.TemporaryDirectory(prefix="motion-fs-") as tmp:
        mid = pathlib.Path(tmp) / f"{track.id}.mid"
        wav = pathlib.Path(tmp) / f"{track.id}.wav"
        write_midi(notes, mid, bpm=score.bpm, program=track.program, bank=track.bank,
                   is_drum=(track.kind == "drums"), duration=score.duration)
        cmd = [
            fs_bin, "-ni", "-q",
            "-F", str(wav),
            "-r", str(score.sr),
            "-g", "0.75",
            "-R", "0", "-C", "0",  # disable built-in reverb/chorus so mix.py glues all tracks in one room
            str(sf2), str(mid),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not wav.exists():
            raise RuntimeError(f"fluidsynth failed on track {track.id}: {res.stderr.strip()}")
        return _read_wav_stereo(wav, n_samples)


# ---------------------------------------------------------------- Pure-Python fallback synth (zero external deps)
def _midi_hz(m: int) -> float:
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _fallback_melodic_track(track: Track, score: Score, n_samples: int) -> np.ndarray:
    sr = score.sr
    out = np.zeros((n_samples, 2), dtype=np.float32)
    prog = track.program
    # Rough timbre families by GM program
    is_string = 48 <= prog <= 55 or 88 <= prog <= 95
    is_pizz = prog == 45
    is_mallet = 8 <= prog <= 15
    is_bass = 32 <= prog <= 39

    for idx, n in enumerate(track.all_notes()):
        f0 = _midi_hz(n.midi_pitch())
        tail = 1.1 if is_string else (0.55 if is_mallet else 0.35)
        dur = n.dur + tail
        i0 = int(n.start * sr)
        if i0 >= n_samples:
            continue
        length = min(n_samples - i0, max(64, int(dur * sr)))
        t = np.arange(length, dtype=np.float32) / sr
        amp = (n.vel / 127.0) ** 1.35 * 0.24

        if is_string:
            att = np.clip(t / 0.32, 0, 1) ** 1.5
            rel = np.clip((dur - t) / 0.65, 0, 1) ** 1.6
            env = att * rel
            w = (np.sin(2 * np.pi * f0 * t)
                 + 0.45 * np.sin(2 * np.pi * f0 * 1.003 * t + 0.5)
                 + 0.35 * np.sin(2 * np.pi * f0 * 0.997 * t + 1.1)
                 + 0.22 * np.sin(2 * np.pi * 2 * f0 * t))
            sig = w * env * amp * 0.55
        elif is_pizz:
            env = np.clip(t / 0.005, 0, 1) * np.exp(-t * 9.5)
            sig = (np.sin(2 * np.pi * f0 * t) + 0.35 * np.sin(4 * np.pi * f0 * t)
                   + 0.14 * np.sin(6 * np.pi * f0 * t)) * env * amp
        elif is_mallet:
            decay = 5.5 if prog == 12 else 2.6  # marimba vs vibraphone
            env = np.clip(t / 0.004, 0, 1) * np.exp(-t * decay)
            overtone = 3.98 if prog == 12 else 4.0
            vib = 1.0 + (0.04 * np.sin(2 * np.pi * 5.2 * t) if prog == 11 else 0.0)
            sig = (np.sin(2 * np.pi * f0 * t) + 0.22 * np.sin(2 * np.pi * f0 * overtone * t) * np.exp(-t * 14)) * env * vib * amp
        elif is_bass:
            att = np.clip(t / 0.015, 0, 1)
            rel = np.clip((n.dur + 0.22 - t) / 0.22, 0, 1)
            env = att * rel * np.exp(-t * 0.6)
            sig = (np.sin(2 * np.pi * f0 * t) + 0.35 * np.sin(4 * np.pi * f0 * t)
                   + 0.12 * np.sin(6 * np.pi * f0 * t)) * env * amp * 1.15
        else:  # warm piano
            att = np.clip(t / 0.008, 0, 1)
            rel = np.clip((dur - t) / 0.35, 0, 1)
            env = att * rel * np.exp(-t * 1.45)
            sig = (np.sin(2 * np.pi * f0 * t)
                   + 0.42 * np.sin(4 * np.pi * f0 * t) * np.exp(-t * 2.2)
                   + 0.18 * np.sin(6 * np.pi * f0 * t) * np.exp(-t * 4.5)
                   + 0.07 * np.sin(8 * np.pi * f0 * t) * np.exp(-t * 8.0)) * env * amp

        pan = np.clip((n.midi_pitch() - 60) / 48.0, -0.35, 0.35)
        out[i0:i0 + length, 0] += sig * np.cos((pan + 1) * np.pi / 4)
        out[i0:i0 + length, 1] += sig * np.sin((pan + 1) * np.pi / 4)
    return out


# ---------------------------------------------------------------- Tactile Apple-style DSP SFX & micro-percussion
def _bandpass(x: np.ndarray, lo: float, hi: float, sr: int, order: int = 2) -> np.ndarray:
    nyq = sr * 0.5
    sos = butter(order, [max(20.0, lo) / nyq, min(nyq * 0.96, hi) / nyq], btype="bandpass", output="sos")
    return sosfilt(sos, x).astype(np.float32)


def _lowpass(x: np.ndarray, hi: float, sr: int, order: int = 2) -> np.ndarray:
    sos = butter(order, min(sr * 0.48, hi) / (sr * 0.5), btype="lowpass", output="sos")
    return sosfilt(sos, x).astype(np.float32)


def _highpass(x: np.ndarray, lo: float, sr: int, order: int = 2) -> np.ndarray:
    sos = butter(order, max(20.0, lo) / (sr * 0.5), btype="highpass", output="sos")
    return sosfilt(sos, x).astype(np.float32)


def _synth_sfx_event(ev: Sfx, sr: int, idx: int) -> np.ndarray:
    """Synthesize a single crisp, organic Apple-style micro-SFX or acoustic percussion hit (mono float32)."""
    rng = np.random.default_rng(104729 + idx * 7919 + int(ev.t * 1000))
    k = ev.kind
    p = max(0.4, ev.pitch)

    if k == "key_tap":
        n = int(0.045 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        noise = rng.standard_normal(n).astype(np.float32)
        click = _bandpass(noise, 1400 * p, 4200 * p, sr) * np.exp(-t * 180)
        body = np.sin(2 * np.pi * (320 * p) * t) * np.exp(-t * 130) * 0.35
        sig = (click * 0.85 + body) * 0.35
    elif k == "send_click":
        n = int(0.16 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        thump = np.sin(2 * np.pi * (145 * np.exp(-t * 18) + 65) * t) * np.exp(-t * 32)
        spark = np.sin(2 * np.pi * (1320 * p) * t) * np.exp(-t * 28) * 0.25
        spark += np.sin(2 * np.pi * (1980 * p) * t) * np.exp(-t * 36) * 0.14
        sig = (thump * 0.55 + spark) * 0.65
    elif k == "morph_whoosh":
        d = max(0.28, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        u = t / d
        env = np.sin(np.pi * u) ** 1.6
        noise = rng.standard_normal(n).astype(np.float32)
        # Layered smooth breathy bands (low warmth + mid silk + airy shimmer)
        lo_band = _bandpass(noise, 180, 520, sr) * (1.0 - 0.3 * u)
        mid_band = _bandpass(noise, 600, 2200, sr) * np.sin(np.pi * np.clip(u * 1.15, 0, 1))
        hi_band = _bandpass(noise, 2600, 5800, sr) * (u ** 1.2) * 0.35
        tone = np.sin(2 * np.pi * (220 + 260 * u) * t) * 0.08
        sig = (lo_band * 0.45 + mid_band * 0.42 + hi_band + tone) * env * 0.58
    elif k == "tick_pop":
        n = int(0.22 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        f = 880.0 * p
        env = np.clip(t / 0.003, 0, 1) * np.exp(-t * 22)
        sig = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 1.5 * t) * np.exp(-t * 14)) * env * 0.42
    elif k == "sweep_shimmer":
        d = max(0.6, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        u = t / d
        env = np.sin(np.pi * u) ** 1.8
        noise = _bandpass(rng.standard_normal(n).astype(np.float32), 2200, 6800, sr)
        tone = (np.sin(2 * np.pi * (1174.66 * p) * t) + 0.5 * np.sin(2 * np.pi * (1760.0 * p) * t)) * 0.14
        sig = (noise * 0.38 + tone) * env * 0.42
    elif k == "roi_draw":
        d = max(0.35, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        u = t / d
        env = np.clip(u / 0.12, 0, 1) * np.clip((1 - u) / 0.18, 0, 1)
        noise = _bandpass(rng.standard_normal(n).astype(np.float32), 1800, 4800, sr)
        # Subtle glass-pencil resonance gliding softly upward
        phase = 2 * np.pi * np.cumsum(520 + 340 * u) / sr
        sig = (noise * 0.28 + np.sin(phase) * 0.14) * env * 0.42
    elif k == "roi_subtract":
        n = int(0.26 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        freq = 360 * p * np.exp(-t * 7.5) + 110
        phase = 2 * np.pi * np.cumsum(freq) / sr
        click = _bandpass(rng.standard_normal(n).astype(np.float32), 900, 2600, sr) * np.exp(-t * 70) * 0.35
        sig = (np.sin(phase) * np.exp(-t * 14) * 0.65 + click) * 0.52
    elif k == "cluster_bloom":
        d = max(0.55, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        sig = np.zeros(n, dtype=np.float32)
        for j, freq in enumerate((587.33, 739.99, 880.0, 1174.66)):  # D5 F#5 A5 D6 open bloom
            t0 = j * 0.055
            dt = np.maximum(0.0, t - t0)
            m = t >= t0
            env = np.where(m, np.clip(dt / 0.015, 0, 1) * np.exp(-dt * 4.8), 0.0)
            sig += (np.sin(2 * np.pi * freq * p * dt) * 0.22 * env).astype(np.float32)
        sig *= 0.68
    elif k == "rise_swell":
        d = max(0.6, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        u = t / d
        env = (u ** 1.9) * np.clip((1.0 - u) / 0.08, 0, 1)
        noise = _bandpass(rng.standard_normal(n).astype(np.float32), 500, 3800, sr)
        sub = np.sin(2 * np.pi * (95 + 115 * u) * t) * 0.32
        sig = (noise * 0.45 + sub) * env * 0.52
    elif k == "cdn_snap":
        n = int(0.32 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        sig = np.zeros(n, dtype=np.float32)
        for j, (t0, f) in enumerate(((0.0, 1046.5), (0.075, 1567.98))):
            dt = np.maximum(0.0, t - t0)
            env = np.where(t >= t0, np.clip(dt / 0.003, 0, 1) * np.exp(-dt * 15), 0.0)
            sig += (np.sin(2 * np.pi * f * p * dt) + 0.3 * np.sin(4 * np.pi * f * p * dt) * np.exp(-dt * 24)) * env * 0.34
        sig *= 0.72
    elif k == "end_impact":
        d = max(1.4, ev.dur)
        n = int(d * sr)
        t = np.arange(n, dtype=np.float32) / sr
        sub_f = 82.0 * np.exp(-t * 3.8) + 46.0
        sub = np.sin(2 * np.pi * np.cumsum(sub_f) / sr) * np.clip(t / 0.008, 0, 1) * np.exp(-t * 2.4)
        air = _lowpass(rng.standard_normal(n).astype(np.float32), 900, sr) * np.exp(-t * 14) * 0.25
        chime = (np.sin(2 * np.pi * 587.33 * t) * 0.14 + np.sin(2 * np.pi * 880.0 * t) * 0.10) * np.exp(-t * 2.6)
        sig = (sub * 0.62 + air + chime) * 0.72
    elif k == "finger_snap":
        n = int(0.09 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        noise = rng.standard_normal(n).astype(np.float32)
        snap = _bandpass(noise, 1800, 4800, sr) * np.exp(-t * 95)
        pre = _bandpass(noise, 2400, 5200, sr) * np.exp(-((t - 0.008) / 0.003) ** 2) * 0.45
        body = np.sin(2 * np.pi * (1650 * p) * t) * np.exp(-t * 110) * 0.22
        sig = (snap * 0.8 + pre + body) * 0.55
    elif k == "rimshot":
        n = int(0.075 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        wood = np.sin(2 * np.pi * (560 * p) * t) * np.exp(-t * 90) + 0.55 * np.sin(2 * np.pi * (1420 * p) * t) * np.exp(-t * 120)
        crack = _bandpass(rng.standard_normal(n).astype(np.float32), 1600, 6200, sr) * np.exp(-t * 110) * 0.55
        sig = (wood * 0.55 + crack) * 0.52
    elif k == "shaker":
        n = int(0.07 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        env = np.clip(t / 0.006, 0, 1) * np.exp(-t * 52)
        sig = _highpass(rng.standard_normal(n).astype(np.float32), 5200, sr) * env * 0.26
    elif k == "soft_kick":
        n = int(0.22 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        f = 135.0 * np.exp(-t * 26.0) + 52.0
        sig = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.clip(t / 0.003, 0, 1) * np.exp(-t * 13.5) * 0.72
    else:
        n = int(0.15 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        sig = np.sin(2 * np.pi * (660 * p) * t) * np.exp(-t * 25) * 0.35

    return (sig * ev.gain).astype(np.float32)


def _render_sfx_list(events: list[Sfx], sr: int, n_samples: int) -> np.ndarray:
    out = np.zeros((n_samples, 2), dtype=np.float32)
    for idx, ev in enumerate(events):
        i0 = int(ev.t * sr)
        if i0 >= n_samples or i0 < 0:
            continue
        mono = _synth_sfx_event(ev, sr, idx)
        length = min(n_samples - i0, len(mono))
        ang = (np.clip(ev.pan, -1.0, 1.0) + 1.0) * np.pi / 4.0
        out[i0:i0 + length, 0] += mono[:length] * np.cos(ang)
        out[i0:i0 + length, 1] += mono[:length] * np.sin(ang)
    return out


def render_score_stems(score: Score) -> tuple[dict[str, np.ndarray], str]:
    """Render every track in `score` to a stereo float32 array (n_samples, 2).

    Returns `(stems_by_track_id, backend_description)`.
    """
    n_samples = int(round(score.duration * score.sr))
    fs_bin = find_fluidsynth()
    sf2 = find_soundfont()
    use_fs = bool(fs_bin and sf2)
    backend = f"FluidSynth · {sf2.stem}" if use_fs else "Python DSP (fallback)"

    stems: dict[str, np.ndarray] = {}
    for tr in score.tracks:
        buf = np.zeros((n_samples, 2), dtype=np.float32)
        if tr.kind in ("midi", "drums") and tr.all_notes():
            if use_fs:
                buf += _render_fluidsynth_track(tr, score, fs_bin, sf2, n_samples)
            elif tr.kind == "midi":
                buf += _fallback_melodic_track(tr, score, n_samples)
            else:
                # Map common GM drums in fallback mode to tactile micro-percussion
                drum_map = {35: "soft_kick", 36: "soft_kick", 37: "rimshot", 38: "rimshot",
                            39: "finger_snap", 42: "shaker", 44: "shaker", 54: "shaker", 70: "shaker", 82: "shaker"}
                evs = [Sfx(drum_map.get(n.midi_pitch(), "rimshot"), n.start, gain=n.vel / 110.0) for n in tr.all_notes()]
                buf += _render_sfx_list(evs, score.sr, n_samples)
        if tr.all_sfx():
            buf += _render_sfx_list(tr.all_sfx(), score.sr, n_samples)
        stems[tr.id] = buf
    return stems, backend
