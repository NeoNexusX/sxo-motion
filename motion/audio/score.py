"""Declarative musical score DSL and pure-Python Standard MIDI File writer.

Every score is a pure function of the scene's timeline (CUTS, SECTIONS, DURATION):
never hardcode isolated seconds when a beat name exists.
"""
from __future__ import annotations

import pathlib
import re
import struct
from dataclasses import dataclass, field

_NOTE_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d)$")


def note_midi(pitch: int | str) -> int:
    """Convert a MIDI integer (0..127) or pitch name ('D4', 'Bb3', 'F#5') to MIDI note number."""
    if isinstance(pitch, int):
        return max(0, min(127, pitch))
    m = _NOTE_RE.fullmatch(str(pitch).strip())
    if not m:
        raise ValueError(f"invalid pitch {pitch!r}: expected MIDI int or note like 'D4', 'Bb3', 'F#5'")
    letter, acc, octave = m.group(1).upper(), m.group(2), int(m.group(3))
    semi = _NOTE_BASE[letter] + (1 if acc == "#" else -1 if acc == "b" else 0)
    return max(0, min(127, (octave + 1) * 12 + semi))


def chord_notes(pitches: list[int | str] | tuple[int | str, ...], start: float, dur: float,
                vel: int = 72, strum: float = 0.0) -> list["Note"]:
    """Build a list of Notes for a chord, optionally rolled gently upward by `strum` seconds per voice."""
    out = []
    for i, p in enumerate(pitches):
        t0 = start + i * strum
        d = max(0.05, dur - i * strum)
        v = max(1, min(127, vel + (i % 2) * 2 - 1))
        out.append(Note(note_midi(p), t0, d, v))
    return out


@dataclass
class Note:
    pitch: int | str
    start: float
    dur: float
    vel: int = 80
    channel: int = 0

    def midi_pitch(self) -> int:
        return note_midi(self.pitch)


@dataclass
class Sfx:
    kind: str
    t: float
    dur: float = 0.25
    gain: float = 1.0
    pitch: float = 1.0
    pan: float = 0.0
    label: str = ""


@dataclass
class Clip:
    start: float
    end: float
    label: str = ""
    notes: list[Note] = field(default_factory=list)
    sfx: list[Sfx] = field(default_factory=list)
    marker_style: str = "auto"  # "auto" | "ticks" | "dots" | "none"

    def event_times(self) -> list[float]:
        """Sorted event timestamps inside this clip (used to draw ticks/dots on the audio draft timeline)."""
        ts = [n.start for n in self.notes] + [s.t for s in self.sfx]
        return sorted(t for t in ts if self.start - 0.02 <= t <= self.end + 0.02)


@dataclass
class Track:
    id: str
    name: str
    color: str
    kind: str = "midi"          # "midi" | "drums" | "sfx"
    program: int = 0            # GM program (0..127)
    bank: int = 0               # GM bank (0 default, 128 drums)
    gain_db: float = 0.0        # track fader in dB
    pan: float = 0.0            # -1.0 (L) .. +1.0 (R)
    reverb: float = 0.25        # reverb send 0..1
    hp_hz: float | None = None  # optional high-pass filter cutoff
    lp_hz: float | None = None  # optional low-pass filter cutoff
    marker_style: str = "none"  # "none" | "ticks" | "dots"
    clips: list[Clip] = field(default_factory=list)

    def add_clip(self, start: float, end: float, label: str = "",
                 notes: list[Note] | None = None, sfx: list[Sfx] | None = None,
                 marker_style: str = "auto") -> Clip:
        c = Clip(start, end, label, list(notes or []), list(sfx or []), marker_style)
        self.clips.append(c)
        return c

    def all_notes(self) -> list[Note]:
        out = []
        for cl in self.clips:
            out.extend(cl.notes)
        return sorted(out, key=lambda n: (n.start, n.midi_pitch()))

    def all_sfx(self) -> list[Sfx]:
        out = []
        for cl in self.clips:
            out.extend(cl.sfx)
        return sorted(out, key=lambda s: s.t)


@dataclass
class Act:
    start: float
    end: float
    name: str
    detail: str = ""


@dataclass
class Dip:
    """Smooth cosine-shaped breath dip on the music bus before a key transition or final drop."""
    t: float
    width: float = 0.28
    depth_db: float = -7.5


@dataclass
class Score:
    title: str
    duration: float
    bpm: float = 120.0
    key: str = ""
    style: str = "apple"
    acts: list[Act] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    dips: list[Dip] = field(default_factory=list)
    target_lufs: float = -14.5
    sr: int = 44100

    def beat(self, n: float) -> float:
        """Convert beat count to seconds at this score's BPM."""
        return n * 60.0 / self.bpm


# ---------------------------------------------------------------- Standard MIDI writer (pure stdlib)
def _vlq(n: int) -> bytes:
    """Variable-length quantity encoding for MIDI delta times."""
    n = max(0, int(n))
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def write_midi(notes: list[Note], path: pathlib.Path, bpm: float = 120.0,
               program: int = 0, bank: int = 0, is_drum: bool = False,
               duration: float | None = None) -> pathlib.Path:
    """Write a single-track Standard MIDI File (format 0, 480 PPQ) for deterministic FluidSynth rendering."""
    ppq = 480
    us_per_beat = round(60_000_000 / bpm)
    ch = 9 if is_drum else 0
    sec_to_tick = lambda s: max(0, round(s * ppq * bpm / 60.0))

    events: list[tuple[int, int, bytes]] = []
    # Tempo meta event
    events.append((0, 0, b"\xFF\x51\x03" + us_per_beat.to_bytes(3, "big")))
    if not is_drum:
        events.append((0, 1, bytes([0xB0 | ch, 0, bank & 0x7F])))   # CC0 bank MSB
        events.append((0, 2, bytes([0xB0 | ch, 32, 0])))            # CC32 bank LSB
        events.append((0, 3, bytes([0xC0 | ch, program & 0x7F])))   # Program change
    else:
        events.append((0, 1, bytes([0xC0 | ch, program & 0x7F])))
    # Reset expression/volume to full clean headroom
    events.append((0, 4, bytes([0xB0 | ch, 7, 112])))
    events.append((0, 5, bytes([0xB0 | ch, 11, 127])))

    for n in notes:
        t0 = sec_to_tick(n.start)
        t1 = max(t0 + 12, sec_to_tick(n.start + n.dur))
        p = n.midi_pitch()
        v = max(1, min(127, int(n.vel)))
        events.append((t0, 20, bytes([0x90 | ch, p, v])))
        events.append((t1, 10, bytes([0x80 | ch, p, 0])))

    if duration is not None:
        events.append((sec_to_tick(duration + 1.5), 99, b"\xFF\x2F\x00"))
    else:
        last = max((e[0] for e in events), default=0) + ppq * 2
        events.append((last, 99, b"\xFF\x2F\x00"))

    events.sort(key=lambda e: (e[0], e[1]))
    body = bytearray()
    prev = 0
    for tick, _, msg in events:
        body += _vlq(tick - prev)
        body += msg
        prev = tick

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, ppq)
    track_chunk = b"MTrk" + struct.pack(">I", len(body)) + bytes(body)
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + track_chunk)
    return path
