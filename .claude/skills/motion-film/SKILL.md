---
name: motion-film
description: 在 motion 仓库里做动效短片并导出成品：版本公告开头、功能演示、宣传短片、讲解动画、致谢卡片、公众号动图（GIF）、网页循环视频。场景是 Python 写的 frame(c, t)，Skia 出帧，ffmpeg 按 motion.yaml 导出 web（WebM）、wechat（分节 GIF、封面、结尾图）、video（1080p 完整版和分段）。风格是独立的风格指南（Apple、Google、亮色融合），每种配一套组件和骨架。只要在这个仓库里要做新片子、改片子、换风格、把新闻稿或功能说明做成动画、出 GIF 或视频、检查或审看导出结果，都先读这个 skill，哪怕对方没提 motion、Skia 或 skill。Use it for any motion graphics, animated GIF, promo video or release opener made in this repo.
---

# 用 motion 框架做动效短片

每次的目标都不一样：一个新版本的公告开头、某个功能的十秒演示、一段讲解动画、一张公众号动图。这份 skill 只管**怎么做、交什么**：同一台引擎、同一套流程、同一组成品规格、同一条质量底线。**长什么样**交给风格指南（`styles/`），**讲什么**由目标和素材决定。

## 固定的和自由的

框架只固定接口，因为引擎、导出和后来接手的人都依赖它：

- **场景契约**：一支片子就是 `scenes/<名>.py`，提供 `SIZE`、`FPS`、`DURATION` 和 `frame(c, t)`。画面只由 t 决定：不读真实时间，不依赖上一帧，随机数用 `hash01()` 这类确定性的。引擎靠这一点多进程乱序出帧、把 GIF 的帧渲染两遍、单独出任意一帧。
- **成品契约**：成品只由 `uv run motion render <名>` 按仓库根目录的 `motion.yaml` 导出到 `out/web`、`out/wechat`、`out/video`，草稿、小样和中间文件都在 `out/temp`。需要新的成品类型就在 motion.yaml 里加一组，不写一次性的导出脚本。
- **内容和框架分开**：片子自己的东西只放在 `scenes/<名>.py`、`scenes/<名>.md`、`scenes/<名>.audio.py`、`assets/<名>/`、`web3d/<名>*.js`，这些都不入库（见 .gitignore）。`motion/` 和 `motion.yaml` 是所有片子共用的，只为通用能力改它们。
- **看过、听过才算完**：命令跑通不等于画面和声音对。画面交付前看联系表、关键帧和每个小节的首尾；配乐交付前**既看音频草稿图 PNG，又直接用 `read_file` 亲耳试听生成的 WAV**，绝不盲交未试听的音轨。

其余都由你决定：讲什么、分几节、多长、用哪种风格、什么镜头、要不要 3D、要不要 GIF 版。

## 风格独立于流程

风格是一份份独立的指南，放在 [styles/](styles/README.md)：

| 风格 | 一句话 | 组件 | 骨架 |
|---|---|---|---|
| [Apple](styles/apple.md)（默认） | 暗场里的发光界面：玻璃卡片、景深、缓慢不停的镜头、渐变字面的大版本号 | `motion.styles.apple` | `assets/templates/apple.py` |
| [Google](styles/google.md) | 参考 Material 3 Expressive：浅色色调表面、会变形的形状、有弹性的运动 | `motion.styles.google` | `assets/templates/google.py` |
| [亮色融合](styles/bright.md) | Apple 亮色 × Google：白底、极淡的极光、浮起的磨砂玻璃窗口、bento 格子、轻轻一弹的胶囊和形状 | `motion.styles.bright` | `assets/templates/bright.py` |

每份指南定这一种风格的颜色、字号的四档、质感、版式、动效曲线、招牌镜头和禁忌；组件把招牌镜头写成了调好参数的函数，质感在代码里，不用每次重新调。选好风格，复制它的骨架开工，从头到尾只用这一份指南；要一种新风格，按 [styles/README.md](styles/README.md) 加一份指南、一套组件和一个骨架。下面的流程和质量底线对所有风格都一样。

想先看一种风格长什么样：`uv run motion example .claude/skills/motion-film/assets/templates/<风格>.py`。

## 质量底线

和风格无关，每支片子都要守住。这些来自真实的审片意见：信息杂乱、多余的文字太多，字号乱，图像不符合生物学，质感简陋。

1. **内容要对。** 素材可以自己生成，也可以用平台和网络上的数据、素材来做，但都不原样照搬，要加工到能把内容讲清楚为止。画了组织、离子图、聚类、谱图的，形状和分布要符合生物学，标注（物种、组织、m/z、加合物、注释、通路）有来源、彼此对得上；来源里没有的数字和结论不上画面。→ [content.md](references/content.md)
2. **一个镜头讲一件事。** 一个标题、讲这件事必需的画面，加上至多一行说明。眉标式的编号、复述标题的副标题、脚注、和这件事无关的界面文字都删掉；同一条信息只出现一次；最忙的一帧在 60 字以内。→ [craft.md「信息量」](references/craft.md#信息量)
3. **字号成体系。** 片子自己说的话（标题、数字、标签）只用风格指南给的四档；重画的界面里的字跟真实界面的字号走。→ [craft.md「字号」](references/craft.md#字号)
4. **风格一致、色彩准确、做足质感。** 只用选定那份指南里的颜色、组件和动效；不临时加指南之外的装饰，也不把两种风格混在一起。指南里的招牌镜头（景深、共享元素、形状变形、极光……）就是这种风格的质感来源，按指南用足，不要因为怕“花”而退回到平铺的幻灯片。同时必须通过**颜色与对比度审核**：品牌 Logo（含 SVG 内联渐变，警惕 `xlink:href` 或重复 `offset` 在 Skia 渲染中洗白）、文字、胶囊、色标条和数据图在当前底色上均完整清晰、无偏色。
5. **片尾有官网。** SXO 的每支片子，最后一个画面都要有 `sxo.bionet.pro`。三套组件的 `end_card()` 都已经带上了。
6. **先给小样，再导出。** 每次修改先出 example 给用户看，用户确认了再完整导出。

`uv run motion text <名>` 把全片能读到的字连同字号、时段列出来，并报告字号有几档、最忙的一帧有多少字：第 2、3 条用它来量，不靠感觉。

## 流程

流程按任务大小伸缩。改一句文案或一个时间点：改 → example 受影响的那一节 → 给用户看。做一支新片子才走完下面全部。

### 1. 读懂目标

给谁看、放在哪（网页、公众号、视频平台）、大概多长、必须出现的信息（版本号、数字、功能名）、品牌约束。信息不全时先用合理的默认值往下做，把假设写进设计文档；只有方向性的分歧（风格完全拿不准、内容取舍有争议）才停下来问。

### 2. 找内容和素材

**新闻和公告只是一份摘要**：它告诉你这次更新了什么，但讲不清楚一个功能，也给不了好画面。要讲清楚、拍得好看，去看产品本身和更大的世界：

- **产品源码**（SpatialXomics，这台机器上是 `~/Desktop/Merge/SpatialXomics`，只读）：功能到底怎么工作、界面长什么样、界面上的原话（i18n 文案）、颜色和色标；
- **用户文档** `docs/zh/guide/*.md`：每个功能完整的说明和截图；
- **首页和线上站点**：`public/content.json` 里的图库是真实的离子图和聚类图；`uv run motion shot https://sxo.bionet.pro assets/<名>/home.png` 能把任何页面截下来当素材，要登录的页面就把前端跑起来截；
- **网络**：公开的质谱成像数据（带物种、器官、m/z、注释的真实离子图）、文献和图谱（核对解剖和分布）、开源图标；
- **平台导出、用户手里的数据**：没有合适的真实数据时，问用户要。

每个镜头需要什么画面、从哪里来、怎么加工，写进设计文档的「素材」表。详见 [content.md](references/content.md)。

### 3. 选风格

按片子放在哪、讲什么、给谁看，从 `styles/` 里选一份，写进设计文档，说明为什么。拿不准就用 Apple（默认）。读完选中的那份指南再动手。

### 4. 写设计文档

把 [assets/design_template.md](assets/design_template.md) 复制成 `scenes/<名>.md`。先做减法：把内容和素材里的信息逐条列出来，划掉这支片子不讲的。再写分镜、每个镜头上的字（逐条，连同字号档）、素材表、风格、小节、GIF 版和发布前要处理的。改文档比改代码便宜，人也能在动手前确认方向。排镜头和节奏读 [craft.md](references/craft.md)。

### 5. 搭场景

把选定风格的骨架 `assets/templates/<风格>.py` 复制成 `scenes/<名>.py`（文件名就是片名，小写加连字符）。骨架演示了契约的每一部分和这种风格的招牌镜头，内容全是示意，按目标改写或删掉。API 查 [engine.md](references/engine.md)。

- 先写 `CUTS`：每一拍一个有名字的时间点，画面代码只引用名字，改节奏只动数字。
- 颜色、字号、缓动都从风格组件里取（`A.TYPE.title`、`A.EASE.enter`），不在画面代码里写死数字。
- 坐标用设计单位（1280×720），渲染时按输出尺寸缩放。文字宽度是实时测的，别手调坐标去对齐文字。
- 数据图用 `motion.data` 加工，重画界面的图标用 `motion.icons`。
- 不变的层用 `once()`，带模糊的层给 `bounds`；只有真正的三维几何才用 3D 图层。
- 本地别的片子（比如 `scenes/v08-promo.py`）可以去看某个镜头怎么实现，但内容和结构按这次的目标来。

### 6. 自查

```bash
uv run motion still --sheet <名>          # 20 格联系表，一张图看完全片 → out/temp/frames/
uv run motion still <名> 3.2 7.5          # 关键时刻的单帧
uv run motion text <名>                   # 全片的字：字号几档、最忙的一帧多少字、每段字的时段
```

用 Read 打开 PNG，像审片的人那样逐项挑毛病：
- **焦点与文案**：这一帧的焦点是什么？每一处字删掉会少什么？
- **数据与质感**：数据图像不像真的组织、真的结果？质感有没有做足，还是像平铺的幻灯片？每拍有没有进场、动作、停留？
- **颜色与对比度审核（必查）**：放大检查品牌 Logo（`S / X / O` 每个笔画与渐变在亮/暗底上是否完整清晰，无洗白或缺失）、文字与背景/极光/卡片的对比度、色标条渐变方向（低→高升序）与数据图色准、是否存在风格色板之外的突兀杂色。

发现问题改代码，再看，直到每一项都过关。

### 7. 出 example 给用户看

```bash
uv run motion example <名>                # 整片：960 宽的 MP4 和 10 格联系表 → out/temp/example/
uv run motion example <名> 2-roi          # 只出改到的那一节；--from、--to 指定任意一段
```

只渲染要看的那一段，几秒钟就出来。把 MP4 和联系表的路径告诉用户，说清这一版改了什么、还有什么拿不准。用户提意见就改，再出 example。不要每改一次就完整渲染、导出一遍：慢，还会生成一堆用户此刻不需要的文件。

### 8. 配乐（画面定稿之后）

**只在用户确认画面小样定稿后再开始配乐**（不要在画面还在大改时反复重配）。

1. **分析脚本与分段**：通读定稿的 `scenes/<名>.py`（`CUTS`、`SECTIONS`、`DURATION` 与每个动画动作）及设计文档，把整片划分为若干音乐段落（`Act`），规划不同段落的配器密度对比与转折点。若针对已渲染好的成片（`out/video/full/<名>-1080p.mp4`，已无对应 `.py`）补配乐，先用 `motion peek` 抽帧或查历史提交确认精确毫秒时间轴，再写支持 `scene=None` 的独立 `scenes/<名>.audio.py`。
2. **确立配乐风格与编曲底线**：从 [audio-styles/](audio-styles/README.md) 选一份风格指南（默认 [Apple](audio-styles/apple.md)，也可按参考曲风格以 `GM 26 Jazz Guitar` + `GM 33 Finger Bass` 组合定制），并严格遵守四条编曲底线：
   - **全局不断拍网格**：全片音乐轨锁定同一条连续节拍网格（`grid_origin=0.0`），切段按最近整拍/整小节进出，**严禁在非整拍小数秒重置鼓点或律动相位**；
   - **单颗粒律动接力**：同一时刻最多只让一个高频切分/颗粒声部在跑（如左声道马林巴与右声道吉他错峰接力），把居中声场留给贝斯与架子鼓，避免中频杂乱打架；
   - **段间无缝衔接**：段落切换靠原声鼓过门（2 拍 Fill）+ 和声解决（如属和弦→主和弦）与配器加减法，**不在中途强行截断或挖响度坑**；
   - **落版呼吸坑与清晰拟音**：只在最终落版前留 1 拍干脆收鼓 + 柔和呼吸坑（`Dip`），让落版自然豁然开朗；拟音严格卡画面毫秒，电平保持清晰可辨（约 `-4 ~ -5.5 dB`），不压过乐队也不被淹没。
3. **选音色先盲听、出草稿并亲耳验收**：写 `scenes/<名>.audio.py`（引用 `scene.T` 节拍名；采用非默认 GM 音色时先出 2 秒短试听带用 `read_file` 试听避坑），运行：

```bash
uv run motion audio <名>              # 输出 WAV、PNG 音频草稿图、交互式 HTML 试听器，并无损合入已有 example 或 full 成片视频（-audio.mp4）
```

**交付给用户前必须先用 `read_file` 完成双检**：① 读 `out/temp/audio/<名>.wav` 亲耳验收音色真实度、音域自然度与拟音清晰度（排查塑料采样、音域过低轰头/过高发尖、和弦撞车）；② 看 `out/temp/audio/<名>-timeline.png` 核对段落对齐、配器层次、呼吸坑与实测响度 dB 曲线。通过后再把草稿图、交互式 HTML 和 `out/temp/example/<名>-audio.mp4` 交给用户试听调整。详见 [references/audio.md](references/audio.md)。

### 9. 导出

用户确认画面小样（及配乐带声小样）之后再完整导出（用户直接要成品时也可以直接导出）。存在 `scenes/<名>.audio.py` 时，`motion.yaml` 中 `audio: true` 的视频（默认 `video` 组完整版和分段 MP4）会自动同步混流音轨，分段视频首尾淡入淡出自动对齐；`web` 默认静音、`wechat` GIF 无音轨。

```bash
uv run motion render <名>             # 只出这一支。不写名字会把 scenes/ 里的所有片子都重出一遍
uv run motion render <名> -p wechat   # 只出一组
```

要出公众号 GIF 或分段视频，场景里要有 `SECTIONS`（每节从上一拍完全退场之后开始，停在这一节画面最完整的那一刻）和一份更紧凑的 `gif` 时间轴，见 [craft.md「小节」](references/craft.md#小节)。规格见 [outputs.md](references/outputs.md)；只想试参数，用 `--config` 指向另一份配置。

### 10. 核对

```bash
uv run motion probe                                   # 每个成品的编码、尺寸、帧率、码率、体积
uv run motion peek wechat/<节>/<名>-<节>.gif           # 抽帧联系表，每格标着时间 → out/temp/peek/
uv run motion peek video/sections/<名>-<节>-1080p.mp4 --edges   # 只看首尾 0.6 s：淡入淡出、残影、停留
```

按 [outputs.md](references/outputs.md) 末尾的核对清单过一遍，先过内容，再过成品。

### 11. 交付

交给用户：成品清单（路径、规格、体积）；用了哪种风格；每张数据图的来源和加工方式；`motion text` 的结论；看了哪些画面、修了什么；画面里的示意数据和需要人确认的地方（同时写进设计文档的「发布前要处理的」）；如果改了引擎，改了什么、为什么、怎么确认已有的片子没变。

**中间文件随手清理**：自查用的单帧、试做的场景、下载了没用上的素材，确认不需要就删掉；`out/temp/` 里只留最新的 example 和用户要看的东西。

## 什么时候改引擎

`motion/` 和 `motion.yaml` 是所有片子共用的。只有一种能力对别的片子也有用时才改它们：新的绘图原语、新的风格组件、新的成品类型、新的导出参数。改之前用 `still` 给已有片子留几张单帧，改完再出一次逐像素比较；然后同步更新 README 和这个 skill 的 references。只服务于一支片子的东西，写在那支片子自己的文件里。

## 参考

- [styles/](styles/README.md)：画面风格指南。先读 README 选风格，再读选中的那一份。
- [audio-styles/](audio-styles/README.md)：配乐风格指南（画面定稿后读；默认 Apple 配乐风格 `audio-styles/apple.md`）。
- [references/audio.md](references/audio.md)：配乐契约、编曲 DSL、SoundFont 混合合成与 DAW 音频草稿图。
- [references/content.md](references/content.md)：找内容和素材、做数据图、核对科学内容、写文案时读。
- [references/craft.md](references/craft.md)：排分镜、定字号和版面、调节奏时读。和风格无关的手法，小节怎么切。
- [references/engine.md](references/engine.md)：写场景时查。场景契约、时间工具、绘图、文字、数据图、风格组件、3D 图层、命令、性能。
- [references/outputs.md](references/outputs.md)：导出和核对时读。每类成品的规格和用途、平台限制、GIF 压缩实测、核对清单。
