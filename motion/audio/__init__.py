"""SXO motion audio engine: declarative score DSL, hybrid SoundFont + DSP synthesis, mastering, and DAW timeline drafts."""
from .mix import MixResult, mix_score, save_wav
from .score import Act, Clip, Dip, Note, Score, Sfx, Track, chord_notes, note_midi, write_midi
from .synth import find_fluidsynth, find_soundfont, render_score_stems
from .timeline import render_timeline_html, render_timeline_png

__all__ = [
    "Act", "Clip", "Dip", "Note", "Score", "Sfx", "Track",
    "MixResult", "chord_notes", "note_midi", "write_midi",
    "find_fluidsynth", "find_soundfont", "render_score_stems",
    "mix_score", "save_wav", "render_timeline_png", "render_timeline_html",
]
