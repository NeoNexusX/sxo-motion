---
name: motion-film
description: 在 motion 仓库里做动效短片并导出成品：版本公告开头、功能演示、宣传短片、讲解动画、致谢卡片、公众号动图（GIF）、网页循环视频。场景是 Python 写的 frame(c, t)，Skia 出帧，ffmpeg 按 motion.yaml 导出 web（WebM）、wechat（分节 GIF、封面、结尾图）、video（1080p 完整版和分段）。只要在这个仓库里要做新片子、改片子、换风格、把新闻稿或功能说明做成动画、出 GIF 或视频、检查导出结果，都先读这个 skill，哪怕对方没提 motion、Skia 或 skill。Use it for any motion graphics, animated GIF, promo video or release opener made in this repo.
---

# 用 motion 框架做动效短片

每次拿到的目标都不一样：一个新版本的公告开头、某个功能的十秒演示、一段讲解动画、一张公众号动图。这个框架管的是**怎么做、交什么**：同一台引擎、同一套流程、同一组成品规格，交付前看过画面。**讲什么、长什么样**由你按目标决定。

## 固定的和自由的

框架只固定接口，因为引擎、导出和后来接手的人都依赖它：

- **场景契约**：一支片子就是 `scenes/<名>.py`，提供 `SIZE`、`FPS`、`DURATION` 和 `frame(c, t)`。画面只由 t 决定：不读真实时间，不依赖上一帧，随机数用 `hash01()` 这类确定性的。引擎靠这一点多进程乱序出帧、把 GIF 的帧渲染两遍、单独出任意一帧。
- **成品契约**：成品只由 `uv run motion render <名>` 按仓库根目录的 `motion.yaml` 导出到 `out/web`、`out/wechat`、`out/video`，草稿和中间文件都在 `out/temp`。规格因此统一、能重出；需要新的成品类型就在 motion.yaml 里加一组，不写一次性的导出脚本。
- **内容和框架分开**：片子自己的东西只放在 `scenes/<名>.py`、`scenes/<名>.md`、`assets/<名>/`、`web3d/<名>*.js`，这些都不入库（见 .gitignore）。`motion/` 和 `motion.yaml` 是所有片子共用的，只为通用能力改它们。
- **看过才算完**：命令跑通不等于画面对。交付前看联系表、关键帧和每个小节的首尾。

其余都由你决定：讲什么、分几节、多长、什么风格、什么镜头、要不要 3D、要不要 GIF 版。references/ 里的参考风格和手法是起点，不是模板。目标变了，片子就该长得不一样；如果新片子和上一支只是换了字，多半是还没想清楚这次要讲什么。

流程按任务大小伸缩。改一句文案或一个时间点：改 → 看受影响的帧 → 重出受影响的成品就够了。做一支新片子才走完下面全部。

## 流程

### 1. 读懂目标

先弄清：给谁看、放在哪（网页、公众号、视频平台）、大概多长、必须出现的信息（版本号、数字、功能名）、品牌约束、内容从哪来。

SXO 的内容通常在前端项目 SpatialXomics 里（这台机器上是 `~/Desktop/Merge/SpatialXomics`，找不到就问用户）：

- 新闻和版本公告：`src/features/news/content/<语言>/<日期>-v<版本>.md`，frontmatter 是标题和摘要，正文按 `##` 分节，数字就写在正文里；
- 设计 token：`src/assets/daisy-theme.css`；色标：`src/shared/viz/colormapLut.ts`；
- 真实界面：把前端跑起来截图当素材，或照着界面在 Skia 里重画。

别人的项目只读不改。信息不全时先用合理的默认值往下做，把假设写进设计文档；只有方向性的分歧（风格完全拿不准、内容取舍有争议）才停下来问。

### 2. 先写设计文档

把 [assets/design_template.md](assets/design_template.md) 复制成 `scenes/<名>.md`，写清一句话、为什么这样做、分镜、小节、视觉语言、GIF 版的差别、发布前要处理的占位数据。改文档比改代码便宜，人也能在动手前确认方向。定风格读 [references/styles.md](references/styles.md)，排镜头和节奏读 [references/craft.md](references/craft.md)。

### 3. 搭场景

把 [assets/scene_template.py](assets/scene_template.py) 复制成 `scenes/<名>.py`（文件名就是片名，小写加连字符）。骨架演示了契约的每一部分，里面的内容全是示意，按目标改写或删掉。API 查 [references/engine.md](references/engine.md)。

- 先写 `CUTS`：每一拍一个有名字的时间点，画面代码只引用名字，改节奏只动数字。
- 坐标用设计单位（默认 1280×720），渲染时按输出尺寸缩放。文字宽度是实时测的，别手调坐标去对齐文字。
- 不变的层（光斑、暗角、虚化背景）用 `once()`，带模糊的层给 `bounds`，不然出帧会慢很多。
- 只有真正的三维几何（球面、粒子、网格）才用 3D 图层；把平面放进透视用 `css3d()` 就够了。
- 本地如果有别的片子（比如 `scenes/v08-opener.py`），可以去看某个手法怎么实现，别照搬它的内容和结构。

### 4. 边做边看

```bash
uv run motion still --sheet <名>          # 20 格联系表，一张图看完全片 → out/temp/frames/
uv run motion still <名> 3.2 7.5          # 关键时刻的单帧
uv run motion render <名> --draft --open  # 960×540、30 fps 的草稿，看节奏
```

用 Read 打开生成的 PNG，真正看一遍：每拍有没有进场、动作、停留；字放不放得下、来不来得及读；元素有没有意外重叠或残留；层次和颜色清不清楚。改代码，再看，直到满意。

### 5. 小节和 GIF 版

- 要出公众号 GIF 或分段视频，就在场景里写 `SECTIONS`：每节一个名字，起止写节拍名（`"rack+0.3"`、`"end-0.2"`），一份小节在完整版和 GIF 版里都能用。不写也能导出，整条算一节，名字是 `all`。
- 小节从上一拍**完全退场之后**开始，停在这一节**画面最完整**的那一刻。结尾的信息需要读，就加 `hold`。
- 要出 GIF，就准备一份 `gif` 时间轴（`CUTS["gif"]` 加 `use_cut()`）：更紧凑，省掉可省的步骤，关掉逐帧变化的颗粒。没有 gif 时间轴，GIF 就用完整版的。
- 为什么这样切，见 [references/craft.md](references/craft.md) 的「小节」；GIF 的体积和限制见 [references/outputs.md](references/outputs.md)。

### 6. 导出

```bash
uv run motion render <名>             # 只出这一支。不写名字会把 scenes/ 里的所有片子都重出一遍
uv run motion render <名> -p wechat   # 只出一组
```

规格见 [references/outputs.md](references/outputs.md)。规格不合适：通用的改动改 motion.yaml；只想试一试，就用 `--config` 指向另一份配置，不动正式的那份。

### 7. 核对

```bash
uv run motion probe                                   # 每个成品的编码、尺寸、帧率、码率、体积
uv run motion peek wechat/<节>/<名>-<节>.gif           # 抽帧联系表，每格标着时间 → out/temp/peek/
uv run motion peek video/sections/<名>-<节>-1080p.mp4 --edges   # 只看首尾 0.6 s：淡入淡出、残影、停留
```

按 [references/outputs.md](references/outputs.md) 末尾的核对清单过一遍。最常见的问题：小节开头残留上一拍的标题或卡片；结尾停在半截动作上；GIF 超出公众号的限制；手机上字太小。

### 8. 交付说明

告诉用户：

- 成品清单：路径、规格、体积；
- 看了哪些画面，发现并修了什么；
- 画面里的占位数据和需要人确认的地方，同时写进设计文档的「发布前要处理的」；
- 如果改了引擎或 motion.yaml：改了什么、为什么、怎么确认已有的片子没变（比如同一时刻的单帧前后逐像素一致）。

## 什么时候改引擎

`motion/` 和 `motion.yaml` 是所有片子共用的。只有一种能力对别的片子也有用时才改它们：新的绘图原语、新的成品类型、新的导出参数。改之前用 `still` 给已有片子留几张单帧，改完再出一次逐像素比较；然后同步更新 README 和这个 skill 的 references。只服务于一支片子的东西，写在那支片子自己的文件里。

## 参考

- [references/engine.md](references/engine.md)：写场景时查。场景契约、时间工具、绘图、文字、3D 图层、命令、性能。
- [references/craft.md](references/craft.md)：排分镜、调节奏时读。和风格无关的动效手法和理由，常用镜头的做法，小节怎么切。
- [references/styles.md](references/styles.md)：定风格时读。风格要定哪些东西，参考风格「暗色界面景深」，其他方向的起点，品牌素材和前端 token。
- [references/outputs.md](references/outputs.md)：导出和核对时读。每类成品的规格和用途、平台限制、GIF 压缩实测、核对清单。
