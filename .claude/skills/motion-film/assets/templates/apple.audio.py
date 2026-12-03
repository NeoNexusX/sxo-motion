"""<片名> · Apple 现代贝斯主线乐队 + 马林巴配乐脚本骨架（电贝斯独奏主线 + 闷音吉他 + 原声架子鼓 + 马林巴 + 轻量电钢）。
风格指南：.claude/skills/motion-film/audio-styles/apple.md。
使用：画面定稿后复制为 scenes/<名>.audio.py，运行 uv run motion audio <名> 生成音频草稿图与带声小样。
"""
from motion.audio import Act, Dip, Note, Score, Sfx
from motion.audio.styles import apple as AA


def score(scene, cut=None) -> Score:
    T = scene.T
    dur = scene.DURATION
    bpm = AA.DEFAULT_BPM
    tr = AA.make_tracks()

    snap_bar = lambda sec: round(sec / 2.0) * 2.0
    snap_beat = lambda sec: round(sec / 0.5) * 0.5

    b_bench = snap_bar(T.bench)
    b_stat = snap_bar(T.stat)
    b_end = snap_beat(T.end)
    b_pre = b_end - 0.5

    acts = [
        Act(0.0, b_bench, "1 提问", "电贝斯独奏引入 + 马林巴轻点"),
        Act(b_bench, b_stat, "2 界面演示", "架子鼓落地 + 贝斯律动 + 闷音切分"),
        Act(b_stat, b_end, "3 数据指标", "叮叮镲推进 + 马林巴 16 分冲刺"),
        Act(b_end, dur, "4 落版", "温暖 D2 贝斯尾句 + Rhodes Dadd9"),
    ]

    # Act 1：厚重指弹电贝斯独奏 + 玫瑰木马林巴精密轻点 + 键击发送
    tr["bass"].add_clip(0.0, b_bench, "Dm9 重贝斯独奏", AA.bass_solo(0.0, b_bench, "D2", bpm, minor=True))
    tr["marimba"].add_clip(0.5, b_bench, "精密轻点", AA.chord_marimba([("Dm9", 0.5, b_bench)], bpm, vel=62, pattern="pulse"))
    tr["sfx"].add_clip(T.ask[0], T.send + 0.15, "键击", sfx=AA.typing_sfx(T.ask[0], T.ask[1], 12) + [Sfx("send_click", T.send, pitch=0.92)])

    # Act 2：整拍暗调乐队落地（下行重贝斯 + 右声道暗色闷音 + 原声重鼓含低通鼓过门 + 低调电钢）
    mid2 = b_bench + (b_stat - b_bench) / 2.0
    tr["bass"].add_clip(b_bench, b_stat, "D→Bb 重律动", AA.groovy_bass([("D2", b_bench, mid2), ("Bb1", mid2, b_stat)], bpm, "mid"))
    tr["muted"].add_clip(b_bench, b_stat, "暗色闷音", AA.muted_funk([("Dm9", b_bench, mid2), ("Bbmaj7", mid2, b_stat)], bpm, vel=72))
    tr["drums"].add_clip(b_bench, b_stat, "原声重鼓", AA.drum_kit(b_bench, b_stat, bpm, "mid", crash_in=True, fill_out=True))
    tr["rhodes"].add_clip(b_bench, b_stat, "暗调薄垫", AA.rhodes_pad(b_bench, mid2 - b_bench, "Dm9", 52) + AA.rhodes_pad(mid2, b_stat - mid2, "Bbmaj7", 54))

    # Act 3：落地通鼓与重低音贝斯推进 + 玫瑰木马林巴接棒 16 分精密疾驰，落版前 1 拍干脆收住
    mid3 = b_stat + (b_pre - b_stat) / 2.0
    tr["bass"].add_clip(b_stat, b_pre, "G→C 重驱", AA.groovy_bass([("G1", b_stat, mid3), ("C2", mid3, b_pre)], bpm, "drive"))
    tr["marimba"].add_clip(b_stat, b_pre, "16分精密疾驰", AA.chord_marimba([("Gm9", b_stat, mid3), ("Cadd9", mid3, b_pre)], bpm, subdiv=0.25, vel=76, pattern="sprint"))
    tr["drums"].add_clip(b_stat, b_pre, "重鼓冲刺", AA.drum_kit(b_stat, b_pre, bpm, "drive", crash_in=True))
    tr["rhodes"].add_clip(b_stat, b_pre, "暗垫托举", AA.rhodes_pad(b_stat, b_pre - b_stat, "Cadd9", 58))

    # Act 4：D1+D2 深沉贝斯收束 + 马林巴克制尾韵 + 重底鼓尾镲 + Rhodes Dm9
    tail = dur - b_end - 0.20
    tr["bass"].add_clip(b_end, dur - 0.15, "D1+D2 深沉收束", [
        Note("D1", b_end, tail, vel=102),
        Note("D2", b_end, tail, vel=104),
    ])
    tr["drums"].add_clip(b_end, b_end + 1.2, "重底鼓+尾镲", [Note(36, b_end, 0.25, vel=104), Note(41, b_end, 0.35, vel=80), Note(49, b_end, 1.2, vel=64)])
    tr["marimba"].add_clip(b_end, b_end + 1.8, "克制尾韵", [Note("D4", b_end, 0.35, vel=64), Note("A4", b_end + 0.5, 0.35, vel=66), Note("E5", b_end + 1.0, 0.55, vel=62)])
    tr["rhodes"].add_clip(b_end, dur - 0.15, "Dm9 余韵", AA.rhodes_pad(b_end, tail, "Dm9", 60))
    tr["sfx"].add_clip(b_end, b_end + 1.4, "落版", sfx=[Sfx("end_impact", b_end, pitch=0.88)])

    return Score(
        title="模板演示",
        duration=dur,
        bpm=bpm,
        key=AA.DEFAULT_KEY,
        style="apple-band",
        acts=acts,
        tracks=list(tr.values()),
        dips=[Dip(b_end - 0.22, width=0.36, depth_db=-6.5)],
        target_lufs=-14.5,
    )
