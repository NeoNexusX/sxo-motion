# 配乐指南与引擎速查

画面定稿之后才开始配乐。配乐脚本是 `scenes/<名>.audio.py`（与 `scenes/<名>.py` 同级，同样不入库），导出 `score(scene, cut)` 返回一个 `Score` 对象。

## 配乐契约

```python
from motion.audio import Act, Dip, Note, Score, Sfx
from motion.audio.styles import apple as AA

def score(scene, cut=None) -> Score:
    T = scene.T  # 直接读当前时间轴的节拍，不写死孤立秒数
    tracks = AA.make_tracks()
    ...
    return Score(
        title="SXO V0.8",
        duration=scene.DURATION,
        bpm=120,
        key="D小调/F大调",
        style="apple",
        acts=[...],
        tracks=list(tracks.values()),
        dips=[...],
    )
```

- **确定性**：与 `frame(c, t)` 一样，配乐渲染完全确定，同一脚本每次生成逐样本一致。
- **节拍对齐**：所有段界、和弦换拍、转折呼吸坑和拟音必须从 `scene.T` 和 `scene.DURATION` 派生。

## 合成后端（方案 A 混合引擎）

1. **优先真采样 SoundFont**：自动查找 `fluidsynth` 与 `assets/soundfonts/*.sf2`（推荐开源 `GeneralUser-GS.sf2`），按轨渲染 44.1 kHz 立体声原声采样干声。
2. **拟音与微打击乐**：`motion/audio/synth.py` 内置 100% 确定性的 Python/SciPy 物理拟音与微打击乐（`key_tap`、`send_click`、`morph_whoosh`、`tick_pop`、`sweep_shimmer`、`roi_draw`、`roi_subtract`、`cluster_bloom`、`rise_swell`、`cdn_snap`、`end_impact`、`finger_snap`、`rimshot`、`shaker`、`soft_kick`）。
3. **零依赖兜底**：若环境没有 FluidSynth 或 `.sf2`，自动切换至内置 NumPy/SciPy 合成器，保证命令不报错。
4. **母带总线**（`motion/audio/mix.py`）：分轨高/低通滤波 → 恒功率声像 → 共享立体声温暖声学房间混响 → 转折呼吸坑自动化（`Dip`）→ `-14.5 LUFS` 响度校准 + `-1.0 dBTP` 柔膝限幅 → 实测 0.12 s 窗口响度 dB 曲线。

## 命令与产物

```bash
uv run motion audio <名> [--cut full] [--open]
```

会在几秒内生成四样东西，**无需重新渲染视频帧**：

| 文件 | 用途 |
|---|---|
| `out/temp/audio/<名>.wav` | 母带立体声 WAV |
| `out/temp/audio/<名>-timeline.png` | 高清静态 DAW 音频草稿图（视频分镜 + 分轨色块与事件刻度 + 实测响度 dB 曲线），agent 用 `read_file` 自检 |
| `out/temp/audio/<名>-timeline.html` | 离线交互式音频草稿播放器（双击打开即播：Space 播停、点时间尺跳转、点分段胶囊循环、**点左侧轨名 Solo 单轨试听**） |
| `out/temp/example/<名>-audio.mp4` | 若已有画面小样，用 `-c:v copy` 无损合入 AAC 音轨的带声预览小样 |

用户确认带声小样后，运行 `uv run motion render <名>` 时，所有 `motion.yaml` 中标有 `audio: true` 的视频（默认 `video` 组的完整版和分段 1080p MP4）会自动同步混流音轨，分段视频自动做 `atrim` 和首尾 0.3 s `afade` 与画面淡入淡出严丝合缝；`web` 默认静音、`wechat` GIF 无音轨。

## 配乐核对清单

交付带声小样与最终成品前逐项检查：

1. **看音频草稿图 PNG**：
   - 分段与画面 `SECTIONS` / 叙事严丝合缝，音乐段界落在连续的全局节拍网格上，没有半拍错位或空洞断层；
   - 同一时刻没有多条密集颗粒律动（如闷音吉他 + 马林巴）同时叠压打架，默认采用极简乐队编制（贝斯独奏主线 + 原声架子鼓 + 闷音吉他/马林巴错峰接力 + 轻量电钢薄衬），配器有清晰的加减层次；
   - 没有中途莫名其妙的早停空隙导致过渡断裂。
2. **看实测响度 dB 曲线**：综合响度在 `-14 ~ -16 LUFS`，峰值 ≤ `-1.0 dBTP`；中段曲线连贯平滑有律动起伏，仅在最终落版前形成一个干净的 V 形呼吸谷，结尾自然淡出无咔哒截断。
3. **核对卡点与电平**：打字、发送、变形、选区扣除、聚类展开、加速完成、落版等关键动画时刻均有对应和声换拍或克制拟音（比音乐主干低 5–7 dB）支撑；少管弦乐、鼓组不重复叠加双层底鼓，贝斯主线清晰不浑浊。
4. **先听小样再导出**：把 `<名>-timeline.png`、`<名>-timeline.html` 和 `<名>-audio.mp4` 交给用户试听，确认后再跑 `uv run motion render <名>`。
