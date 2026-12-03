"""DAW-style audio draft timeline renderer: static Skia PNG + self-contained interactive HTML player.

Both artifacts render the exact same layout:
  - Header (title, duration, BPM, key, Act pills)
  - Time ruler + Video storyboard (视频分镜) row
  - Multi-track colored clip blocks with internal event ticks / pulse dots
  - Real measured loudness curve (实测响度 dB)
  - Interactive HTML additionally supports Play/Pause, click-to-seek, Act looping, and click-track Solo!
"""
from __future__ import annotations

import base64
import html
import json
import pathlib
import subprocess
import tempfile

import imageio_ffmpeg
import numpy as np
import skia

from .. import gfx
from ..gfx import box, color, fade_color, paint, rrect
from ..text import measure, text
from .mix import MixResult, save_wav
from .score import Score, Track

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# Dark DAW palette inspired by pro audio timeline cards
BG = "#0c0d11"
PANEL = "#12141a"
GRID = "rgba(255,255,255,.07)"
GRID_ACT = "rgba(127,176,255,.26)"
TEXT_MAIN = "#f4f4f5"
TEXT_SUB = "#a1a1aa"
TEXT_DIM = "#71717a"
ACT_BG = "#161b26"
ACT_BORDER = "rgba(127,176,255,.28)"


def _hex_to_rgba(h: str, a: float) -> str:
    c = color(h)
    return f"rgba({(c >> 16) & 255},{(c >> 8) & 255},{c & 255},{a:.3f})"


def _fit_text(s: str, max_w: float, size: float, weight: int = 500) -> str:
    if not s or max_w < 14:
        return ""
    if measure(s, size, weight) <= max_w:
        return s
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if measure(s[:mid] + "…", size, weight) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return (s[:lo] + "…") if lo > 0 else ""


def _clip_marker_mode(tr: Track, cl_style: str) -> str:
    if cl_style != "auto":
        return cl_style
    if tr.marker_style != "none":
        return tr.marker_style
    if tr.kind == "drums":
        return "ticks"
    return "none"


def render_timeline_png(score: Score, mix: MixResult, out_path: pathlib.Path) -> pathlib.Path:
    """Render a crisp 2x retina PNG of the DAW audio draft timeline with real measured loudness curve."""
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    W = 1360
    LEFT = 166
    RIGHT = 28
    TW = W - LEFT - RIGHT
    ROW_H = 44
    GAP = 7
    LOUD_H = 88
    HEADER_H = 112
    RULER_H = 26
    ACT_ROW_H = 42
    FOOTER_H = 54

    n_tracks = len(score.tracks)
    y_ruler = HEADER_H
    y_acts = y_ruler + RULER_H
    y_tracks = y_acts + ACT_ROW_H + 8
    y_loud = y_tracks + n_tracks * (ROW_H + GAP) + 10
    H = y_loud + LOUD_H + FOOTER_H

    DPR = 2.0
    prev_dpr = gfx.DPR
    gfx.DPR = DPR
    try:
        surf = skia.Surface(int(W * DPR), int(H * DPR))
        c = surf.getCanvas()
        c.scale(DPR, DPR)
        c.clear(color(BG))

        tx = lambda sec: LEFT + (max(0.0, min(score.duration, sec)) / max(0.001, score.duration)) * TW

        # Header title + meta
        text(c, 28, 38, f"{score.title} 配乐脚本时间轴", 22, 600, TEXT_MAIN)
        meta = f"{score.duration:.1f}s · {score.bpm:g} BPM" + (f" · {score.key}" if score.key else "") + f" · {score.style}"
        text(c, 28 + measure(f"{score.title} 配乐脚本时间轴", 22, 600) + 18, 38, meta, 15, 400, TEXT_SUB)

        # Top act navigation pills
        px = 28.0
        for act in score.acts:
            pw = measure(act.name, 13, 500) + 22
            if px + pw > W - 28:
                break
            box(c, px, 58, pw, 28, 8, bg="rgba(255,255,255,.045)", border=(1, "rgba(255,255,255,.11)"))
            text(c, px + pw / 2, 76, act.name, 13, 500, TEXT_SUB, align="center")
            px += pw + 8

        # Ruler ticks (every 2s, plus end)
        step = 2 if score.duration <= 40 else 5
        grid_top = y_acts
        grid_bot = y_loud + LOUD_H
        sec_marks = list(range(0, int(score.duration) + 1, step))
        if score.duration - sec_marks[-1] >= 0.8:
            sec_marks.append(score.duration)
        for s in sec_marks:
            x = tx(s)
            lbl = f"{int(s)}s" if abs(s - round(s)) < 0.05 else f"{s:.1f}s"
            align = "right" if s >= score.duration - 0.1 else "center"
            text(c, x, y_ruler + 16, lbl, 12, 400, TEXT_DIM, mono=True, align=align)
            c.drawLine(x, grid_top, x, grid_bot, paint(GRID, stroke=1))

        # Dashed vertical dividers at Act boundaries
        dash = skia.DashPathEffect.Make([4, 4], 0)
        for act in score.acts[1:]:
            x = tx(act.start)
            p = paint(GRID_ACT, stroke=1.1)
            p.setPathEffect(dash)
            c.drawLine(x, grid_top, x, grid_bot, p)

        # Row 0: 视频分镜 (Acts)
        text(c, 28, y_acts + 26, "视频分镜", 14, 500, TEXT_SUB)
        for act in score.acts:
            x0, x1 = tx(act.start) + 1.5, tx(act.end) - 1.5
            w = max(8.0, x1 - x0)
            box(c, x0, y_acts + 2, w, ACT_ROW_H - 4, 9, bg=ACT_BG, border=(1.1, ACT_BORDER))
            lbl = _fit_text(act.name, w - 14, 14, 600)
            if lbl:
                text(c, x0 + w / 2, y_acts + 26, lbl, 14, 600, TEXT_MAIN, align="center")

        # Instrument & SFX tracks
        for idx, tr in enumerate(score.tracks):
            y = y_tracks + idx * (ROW_H + GAP)
            # Track header dot + label
            c.drawCircle(24, y + ROW_H / 2, 4.2, paint(tr.color))
            text(c, 36, y + ROW_H / 2 + 5, tr.name, 14, 500, TEXT_MAIN)
            # Subtle lane divider
            c.drawLine(LEFT, y + ROW_H + GAP / 2, W - RIGHT, y + ROW_H + GAP / 2, paint("rgba(255,255,255,.04)", stroke=1))

            for cl in tr.clips:
                x0, x1 = tx(cl.start) + 1.5, tx(cl.end) - 1.5
                w = max(10.0, x1 - x0)
                box(c, x0, y + 3, w, ROW_H - 6, 8,
                    bg=_hex_to_rgba(tr.color, 0.22),
                    border=(1.2, _hex_to_rgba(tr.color, 0.72)))

                # Event ticks or pulse dots inside the clip
                mode = _clip_marker_mode(tr, cl.marker_style)
                ev_ts = cl.event_times()
                if mode == "ticks" and ev_ts:
                    for et in ev_ts:
                        ex = tx(et)
                        if x0 + 3 <= ex <= x1 - 3:
                            c.drawLine(ex, y + 7, ex, y + ROW_H - 7, paint(_hex_to_rgba(tr.color, 0.48), stroke=1.3))
                elif mode == "dots" and ev_ts:
                    for et in ev_ts:
                        ex = tx(et)
                        if x0 + 4 <= ex <= x1 - 4:
                            c.drawCircle(ex, y + ROW_H - 9, 2.2, paint(_hex_to_rgba(tr.color, 0.85)))

                # Clip text label
                lbl = _fit_text(cl.label, w - 10, 12, 500)
                if lbl:
                    text(c, x0 + w / 2, y + ROW_H / 2 + 4.5, lbl, 12, 500, TEXT_MAIN, align="center")

        # Bottom row: 实测响度 dB curve (use 5th..99th percentile so fades don't flatten the active range)
        box(c, LEFT, y_loud, TW, LOUD_H, 10, bg="rgba(255,255,255,.025)", border=(1, "rgba(255,255,255,.09)"))
        valid = mix.curve_db[mix.curve_db > -34.0]
        lo_db = float(np.floor(np.percentile(valid, 3) - 4)) if len(valid) else -28.0
        hi_db = float(np.ceil(np.max(valid) + 2)) if len(valid) else -8.0
        lo_db = max(-32.0, min(lo_db, -24.0))
        hi_db = max(hi_db, -10.0)

        text(c, 28, y_loud + 36, "实测响度 dB", 13, 500, TEXT_SUB)
        text(c, 28, y_loud + 58, f"{hi_db:.0f} ~ {lo_db:.0f}", 12, 400, TEXT_DIM, mono=True)

        # Horizontal reference grid inside loudness box
        for frac in (0.25, 0.5, 0.75):
            ly = y_loud + 8 + frac * (LOUD_H - 16)
            c.drawLine(LEFT + 2, ly, W - RIGHT - 2, ly, paint("rgba(255,255,255,.045)", stroke=1))

        # Build loudness polygon + stroke path
        if len(mix.curve_times) > 1:
            line = skia.Path()
            fill = skia.Path()
            for i, (ts, db) in enumerate(zip(mix.curve_times, mix.curve_db)):
                lx = tx(float(ts))
                norm = np.clip((float(db) - lo_db) / max(1.0, hi_db - lo_db), 0.0, 1.0)
                ly = y_loud + LOUD_H - 8 - norm * (LOUD_H - 16)
                if i == 0:
                    line.moveTo(lx, ly)
                    fill.moveTo(lx, y_loud + LOUD_H - 4)
                    fill.lineTo(lx, ly)
                else:
                    line.lineTo(lx, ly)
                    fill.lineTo(lx, ly)
            fill.lineTo(tx(float(mix.curve_times[-1])), y_loud + LOUD_H - 4)
            fill.close()
            c.drawPath(fill, paint("rgba(56,189,248,.14)"))
            c.drawPath(line, paint("#38bdf8", stroke=2.0))

        # Footer summary bar
        fy = y_loud + LOUD_H + 32
        summary = (f"综合响度 {mix.lufs:.1f} LUFS  ·  峰值 {mix.peak_dbtp:.1f} dBTP  ·  "
                   f"合成后端: {mix.backend}  ·  交互试听请打开同名 HTML")
        text(c, 28, fy, summary, 13, 400, TEXT_SUB)

        img = surf.makeImageSnapshot()
        out_path.write_bytes(bytes(img.encodeToData(skia.kPNG, 100)))
        return out_path
    finally:
        gfx.DPR = prev_dpr


def _encode_m4a_b64(audio: np.ndarray, sr: int, bitrate: str = "96k") -> str:
    """Encode stereo float32 audio to compact base64 M4A (AAC) via bundled ffmpeg for offline HTML playback."""
    with tempfile.TemporaryDirectory(prefix="motion-m4a-") as tmp:
        wav_p = pathlib.Path(tmp) / "in.wav"
        m4a_p = pathlib.Path(tmp) / "out.m4a"
        save_wav(audio, wav_p, sr)
        cmd = [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(wav_p), "-c:a", "aac", "-b:a", bitrate, "-movflags", "+faststart", str(m4a_p),
        ]
        subprocess.run(cmd, check=True)
        return base64.b64encode(m4a_p.read_bytes()).decode("ascii")


def render_timeline_html(score: Score, mix: MixResult, out_path: pathlib.Path) -> pathlib.Path:
    """Render a self-contained offline interactive DAW HTML audio draft player (no server needed).

    Features:
      - Exact visual match to the dark DAW timeline (video acts, 8 colored tracks, ticks/dots, measured dB curve)
      - Play/Pause (Space), click anywhere to seek, click top Act pill to jump/loop section
      - Click left track name to Solo that individual stem, click again to return to full mix
      - Real-time bottom status strip showing playhead timestamp, active Act, measured dB, and active clips
    """
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    master_b64 = _encode_m4a_b64(mix.master, mix.sr, "128k")
    stems_b64 = {tr.id: _encode_m4a_b64(mix.stems[tr.id], mix.sr, "80k") for tr in score.tracks}

    payload = {
        "title": score.title,
        "duration": score.duration,
        "bpm": score.bpm,
        "key": score.key,
        "style": score.style,
        "lufs": round(mix.lufs, 1),
        "peak": round(mix.peak_dbtp, 1),
        "backend": mix.backend,
        "acts": [{"start": a.start, "end": a.end, "name": a.name, "detail": a.detail} for a in score.acts],
        "tracks": [
            {
                "id": tr.id,
                "name": tr.name,
                "color": tr.color,
                "kind": tr.kind,
                "marker": tr.marker_style,
                "clips": [
                    {
                        "start": cl.start,
                        "end": cl.end,
                        "label": cl.label,
                        "marker": _clip_marker_mode(tr, cl.marker_style),
                        "events": [round(et, 3) for et in cl.event_times()],
                    }
                    for cl in tr.clips
                ],
            }
            for tr in score.tracks
        ],
        "curveT": [round(float(v), 2) for v in mix.curve_times],
        "curveDb": [round(float(v), 1) for v in mix.curve_db],
        "master": master_b64,
        "stems": stems_b64,
    }

    title_esc = html.escape(f"{score.title} 配乐脚本时间轴")
    data_json = json.dumps(payload, ensure_ascii=False)

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title_esc}</title>
<style>
  :root {{ --bg:#0c0d11; --panel:#12141a; --line:rgba(255,255,255,.08); --fg:#f4f4f5; --muted:#a1a1aa; --dim:#71717a; --accent:#60a5fa; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","SF Pro Display",sans-serif; user-select:none; }}
  .wrap {{ max-width:1380px; margin:0 auto; background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:22px 24px 18px; box-shadow:0 24px 70px rgba(0,0,0,.55); }}
  .head {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; margin-bottom:14px; }}
  .title {{ font-size:20px; font-weight:600; letter-spacing:-0.01em; }}
  .meta {{ font-size:13px; color:var(--muted); margin-left:12px; font-weight:400; }}
  .controls {{ display:flex; align-items:center; gap:8px; }}
  button {{ background:rgba(255,255,255,.06); color:var(--fg); border:1px solid rgba(255,255,255,.12); border-radius:9px; padding:6px 13px; font-size:13px; cursor:pointer; transition:.15s; }}
  button:hover {{ background:rgba(255,255,255,.12); }}
  button.primary {{ background:#2563eb; border-color:#3b82f6; font-weight:600; }}
  button.primary:hover {{ background:#3b82f6; }}
  button.active {{ background:rgba(96,165,250,.22); border-color:#60a5fa; color:#bfdbfe; }}
  .acts {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:16px; }}
  .act-pill {{ padding:5px 12px; font-size:12px; border-radius:8px; background:rgba(255,255,255,.04); color:var(--muted); border:1px solid rgba(255,255,255,.1); cursor:pointer; }}
  .act-pill.on {{ background:rgba(96,165,250,.2); border-color:#60a5fa; color:#fff; }}
  .daw {{ position:relative; display:grid; grid-template-columns:156px 1fr; row-gap:6px; align-items:center; }}
  .ruler {{ position:relative; height:22px; font-size:11px; color:var(--dim); font-family:ui-monospace,SFMono-Regular,Menlo,monospace; cursor:pointer; }}
  .ruler span {{ position:absolute; transform:translateX(-50%); top:3px; }}
  .t-label {{ display:flex; align-items:center; gap:8px; font-size:13px; padding:6px 10px 6px 4px; border-radius:8px; cursor:pointer; transition:.12s; white-space:nowrap; }}
  .t-label:hover {{ background:rgba(255,255,255,.06); }}
  .t-label.solo {{ background:rgba(96,165,250,.18); color:#fff; font-weight:600; }}
  .t-label.dim {{ opacity:.38; }}
  .dot {{ width:8px; height:8px; border-radius:50%; flex:none; }}
  .lane {{ position:relative; height:38px; border-bottom:1px solid rgba(255,255,255,.035); cursor:pointer; }}
  .lane.act-lane {{ height:36px; border-bottom:none; margin-bottom:4px; }}
  .lane.dim {{ opacity:.28; }}
  .clip {{ position:absolute; top:3px; bottom:3px; border-radius:7px; border:1px solid; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:500; padding:0 6px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
  .clip.act-clip {{ background:#161b26; border-color:rgba(127,176,255,.28); color:#f4f4f5; font-weight:600; }}
  .ev-tick {{ position:absolute; top:4px; bottom:4px; width:1.5px; opacity:.5; pointer-events:none; }}
  .ev-dot {{ position:absolute; bottom:4px; width:4px; height:4px; border-radius:50%; transform:translateX(-50%); opacity:.85; pointer-events:none; }}
  .loud-row {{ position:relative; height:84px; background:rgba(255,255,255,.025); border:1px solid var(--line); border-radius:9px; overflow:hidden; cursor:pointer; margin-top:6px; }}
  .playhead {{ position:absolute; top:22px; bottom:0; width:1.5px; background:#60a5fa; box-shadow:0 0 10px #60a5fa; pointer-events:none; z-index:20; left:156px; }}
  .gridline {{ position:absolute; top:0; bottom:0; width:1px; background:rgba(255,255,255,.06); pointer-events:none; }}
  .actline {{ position:absolute; top:0; bottom:0; width:0; border-left:1px dashed rgba(127,176,255,.25); pointer-events:none; }}
  .status {{ margin-top:16px; padding-top:12px; border-top:1px solid var(--line); display:flex; flex-direction:column; gap:5px; font-size:13px; }}
  .status-top {{ display:flex; flex-wrap:wrap; align-items:center; gap:10px; }}
  .badge {{ font-family:ui-monospace,Menlo,monospace; background:rgba(255,255,255,.08); padding:2px 8px; border-radius:6px; font-weight:600; color:#fff; }}
  .hint {{ font-size:12px; color:var(--dim); }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div>
      <span class="title" id="tTitle"></span>
      <span class="meta" id="tMeta"></span>
    </div>
    <div class="controls">
      <button id="btnPlay" class="primary">▶ 播放 (Space)</button>
      <button id="btnLoop">循环当前段</button>
      <button id="btnAll" class="active">全部轨道</button>
    </div>
  </div>
  <div class="acts" id="actPills"></div>
  <div class="daw" id="daw">
    <div></div>
    <div class="ruler" id="ruler"></div>
    <div class="t-label" style="cursor:default;color:var(--muted)">视频分镜</div>
    <div class="lane act-lane" id="actLane"></div>
  </div>
  <div class="status">
    <div class="status-top">
      <span class="badge" id="curTime">0.00s</span>
      <span id="curAct"></span>
      <span style="color:var(--muted)" id="curDb"></span>
    </div>
    <div style="color:var(--muted)" id="curClips"></div>
    <div class="hint" id="footerInfo">点左侧轨名可 Solo 单轨试听 · 点顶部分段可跳段 · 点任意时间位置跳转</div>
  </div>
</div>

<script>
const D = {data_json};
document.getElementById('tTitle').textContent = D.title + ' 配乐脚本时间轴';
document.getElementById('tMeta').textContent = `${{D.duration.toFixed(1)}}s · ${{D.bpm}} BPM${{D.key ? ' · ' + D.key : ''}} · ${{D.lufs}} LUFS · 峰值 ${{D.peak}} dBTP`;
document.getElementById('footerInfo').textContent = `点左侧轨名可 Solo 单轨试听 · 点顶部分段可跳段/循环 · 合成后端: ${{D.backend}}`;

const daw = document.getElementById('daw');
const pct = t => (Math.max(0, Math.min(D.duration, t)) / D.duration * 100).toFixed(4) + '%';

function hexRgba(hex, a) {{
  const v = parseInt(hex.replace('#',''), 16);
  return `rgba(${{(v>>16)&255}},${{(v>>8)&255}},${{v&255}},${{a}})`;
}}

// Ruler
const ruler = document.getElementById('ruler');
const step = D.duration <= 40 ? 2 : 5;
for (let s = 0; s <= D.duration; s += step) {{
  const sp = document.createElement('span');
  sp.style.left = pct(s);
  sp.textContent = s + 's';
  ruler.appendChild(sp);
}}

// Act pills & video storyboard lane
const actPills = document.getElementById('actPills');
const actLane = document.getElementById('actLane');
let loopActIdx = -1;

D.acts.forEach((a, i) => {{
  const pill = document.createElement('div');
  pill.className = 'act-pill';
  pill.textContent = a.name;
  pill.onclick = () => {{
    seekTo(a.start + 0.001);
    if (loopActIdx === i) {{ loopActIdx = -1; pill.classList.remove('on'); btnLoop.classList.remove('active'); }}
    else {{ loopActIdx = i; document.querySelectorAll('.act-pill').forEach(p=>p.classList.remove('on')); pill.classList.add('on'); btnLoop.classList.add('active'); if (!playing) togglePlay(); }}
  }};
  actPills.appendChild(pill);

  const cl = document.createElement('div');
  cl.className = 'clip act-clip';
  cl.style.left = pct(a.start);
  cl.style.width = `calc(${{pct(a.end - a.start)}} - 3px)`;
  cl.textContent = a.name;
  actLane.appendChild(cl);
}});

function addGrid(el) {{
  for (let s = 0; s <= D.duration; s += step) {{
    const g = document.createElement('div'); g.className = 'gridline'; g.style.left = pct(s); el.appendChild(g);
  }}
  D.acts.slice(1).forEach(a => {{
    const g = document.createElement('div'); g.className = 'actline'; g.style.left = pct(a.start); el.appendChild(g);
  }});
}}
addGrid(actLane);

// Tracks
let soloId = null;
const labelEls = {{}};
const laneEls = {{}};

D.tracks.forEach(tr => {{
  const lbl = document.createElement('div');
  lbl.className = 't-label';
  lbl.innerHTML = `<span class="dot" style="background:${{tr.color}}"></span><span>${{tr.name}}</span>`;
  lbl.onclick = () => setSolo(soloId === tr.id ? null : tr.id);
  daw.appendChild(lbl);
  labelEls[tr.id] = lbl;

  const lane = document.createElement('div');
  lane.className = 'lane';
  addGrid(lane);
  tr.clips.forEach(cl => {{
    const el = document.createElement('div');
    el.className = 'clip';
    el.style.left = pct(cl.start);
    el.style.width = `calc(${{pct(cl.end - cl.start)}} - 3px)`;
    el.style.background = hexRgba(tr.color, 0.22);
    el.style.borderColor = hexRgba(tr.color, 0.72);
    el.textContent = cl.label;
    const span = Math.max(0.001, cl.end - cl.start);
    if (cl.marker === 'ticks') {{
      cl.events.forEach(et => {{
        const tk = document.createElement('div'); tk.className = 'ev-tick';
        tk.style.left = ((et - cl.start) / span * 100) + '%';
        tk.style.background = tr.color;
        el.appendChild(tk);
      }});
    }} else if (cl.marker === 'dots') {{
      cl.events.forEach(et => {{
        const dt = document.createElement('div'); dt.className = 'ev-dot';
        dt.style.left = ((et - cl.start) / span * 100) + '%';
        dt.style.background = tr.color;
        el.appendChild(dt);
      }});
    }}
    lane.appendChild(el);
  }});
  daw.appendChild(lane);
  laneEls[tr.id] = lane;
}});

// Loudness curve SVG
const valid = D.curveDb.filter(v => v > -34).sort((a,b)=>a-b);
const p3 = valid.length ? valid[Math.floor(valid.length * 0.03)] : -26;
const loDb = Math.max(-32, Math.min(-24, Math.floor(p3 - 4)));
const hiDb = Math.max(-10, Math.ceil((valid.length ? valid[valid.length-1] : -10) + 2));
const loudLbl = document.createElement('div');
loudLbl.style.cssText = 'font-size:12px;color:var(--muted);line-height:1.5;padding-left:4px';
loudLbl.innerHTML = `实测响度 dB<br><span style="color:var(--dim);font-family:ui-monospace,monospace">${{hiDb}} ~ ${{loDb}}</span>`;
daw.appendChild(loudLbl);

const loudBox = document.createElement('div');
loudBox.className = 'loud-row';
addGrid(loudBox);
const pts = D.curveT.map((t, i) => {{
  const x = (t / D.duration) * 1000;
  const norm = Math.max(0, Math.min(1, (D.curveDb[i] - loDb) / (hiDb - loDb)));
  const y = 78 - norm * 70;
  return `${{x.toFixed(1)}},${{y.toFixed(1)}}`;
}});
const poly = `0,84 ${{pts.join(' ')}} 1000,84`;
loudBox.innerHTML += `<svg viewBox="0 0 1000 84" preserveAspectRatio="none" style="width:100%;height:100%;display:block">
  <polygon points="${{poly}}" fill="rgba(56,189,248,.16)"/>
  <polyline points="${{pts.join(' ')}}" fill="none" stroke="#38bdf8" stroke-width="2" vector-effect="non-scaling-stroke"/>
</svg>`;
daw.appendChild(loudBox);

// Playhead overlay
const playhead = document.createElement('div');
playhead.className = 'playhead';
daw.appendChild(playhead);

// Web Audio API multi-stem player (zero CORS issues via inline base64 M4A)
let ctx = null, buffers = {{}}, srcNode = null, playing = false, startAt = 0, offset = 0;

function b64ToBuf(b64) {{
  const bin = atob(b64), arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return arr.buffer;
}}

async function ensureAudio() {{
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
  if (ctx.state === 'suspended') await ctx.resume();
  const key = soloId || '__master__';
  if (!buffers[key]) {{
    const raw = soloId ? D.stems[soloId] : D.master;
    buffers[key] = await ctx.decodeAudioData(b64ToBuf(raw));
  }}
  return buffers[key];
}}

async function startPlay(fromSec) {{
  stopSource();
  const buf = await ensureAudio();
  srcNode = ctx.createBufferSource();
  srcNode.buffer = buf;
  srcNode.connect(ctx.destination);
  offset = Math.max(0, Math.min(D.duration - 0.02, fromSec));
  startAt = ctx.currentTime - offset;
  srcNode.start(0, offset);
  playing = true;
  btnPlay.textContent = '⏸ 暂停 (Space)';
  srcNode.onended = () => {{
    if (playing && currentTime() >= D.duration - 0.05) {{ playing = false; offset = 0; btnPlay.textContent = '▶ 播放 (Space)'; }}
  }};
}}

function stopSource() {{
  if (srcNode) {{ try {{ srcNode.onended = null; srcNode.stop(); }} catch(e){{}} srcNode = null; }}
}}

function currentTime() {{
  return playing && ctx ? Math.min(D.duration, ctx.currentTime - startAt) : offset;
}}

async function togglePlay() {{
  if (playing) {{ offset = currentTime(); stopSource(); playing = false; btnPlay.textContent = '▶ 播放 (Space)'; }}
  else {{ await startPlay(offset >= D.duration - 0.05 ? 0 : offset); }}
}}

function seekTo(sec) {{
  offset = Math.max(0, Math.min(D.duration, sec));
  if (playing) startPlay(offset);
  updateUI(offset);
}}

function setSolo(id) {{
  soloId = id;
  btnAll.classList.toggle('active', !soloId);
  D.tracks.forEach(tr => {{
    labelEls[tr.id].classList.toggle('solo', soloId === tr.id);
    labelEls[tr.id].classList.toggle('dim', !!soloId && soloId !== tr.id);
    laneEls[tr.id].classList.toggle('dim', !!soloId && soloId !== tr.id);
  }});
  if (playing) startPlay(currentTime());
}}

const btnPlay = document.getElementById('btnPlay');
const btnLoop = document.getElementById('btnLoop');
const btnAll = document.getElementById('btnAll');
btnPlay.onclick = togglePlay;
btnAll.onclick = () => setSolo(null);
btnLoop.onclick = () => {{
  if (loopActIdx >= 0) {{ loopActIdx = -1; btnLoop.classList.remove('active'); document.querySelectorAll('.act-pill').forEach(p=>p.classList.remove('on')); }}
  else {{
    const t = currentTime();
    const idx = Math.max(0, D.acts.findIndex(a => t >= a.start && t <= a.end));
    loopActIdx = idx; btnLoop.classList.add('active');
    document.querySelectorAll('.act-pill')[idx]?.classList.add('on');
  }}
}};

[ruler, actLane, loudBox, ...Object.values(laneEls)].forEach(el => {{
  el.addEventListener('click', e => {{
    const r = el.getBoundingClientRect();
    seekTo(((e.clientX - r.left) / r.width) * D.duration);
  }});
}});

window.addEventListener('keydown', e => {{
  if (e.code === 'Space') {{ e.preventDefault(); togglePlay(); }}
}});

function updateUI(t) {{
  const lw = ruler.getBoundingClientRect().width;
  playhead.style.left = (156 + (t / D.duration) * lw) + 'px';
  document.getElementById('curTime').textContent = t.toFixed(2) + 's';
  const act = D.acts.find(a => t >= a.start && t <= a.end) || D.acts[D.acts.length - 1];
  document.getElementById('curAct').textContent = act ? `${{act.name}}${{act.detail ? ' · ' + act.detail : ''}}` : '';
  const ci = Math.min(D.curveDb.length - 1, Math.max(0, Math.round((t / D.duration) * (D.curveDb.length - 1))));
  document.getElementById('curDb').textContent = `响度 ${{D.curveDb[ci].toFixed(1)}} dB`;
  const active = [];
  D.tracks.forEach(tr => {{
    const cl = tr.clips.find(c => t >= c.start && t <= c.end);
    if (cl && cl.label) active.push(`${{tr.name.split(' ')[0]}}:${{cl.label}}`);
  }});
  document.getElementById('curClips').textContent = active.join(' · ') || '—';
}}

function tick() {{
  if (playing) {{
    const t = currentTime();
    if (loopActIdx >= 0) {{
      const a = D.acts[loopActIdx];
      if (t >= a.end - 0.02) startPlay(a.start);
    }}
    updateUI(t);
  }}
  requestAnimationFrame(tick);
}}
updateUI(0);
tick();
</script>
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path
