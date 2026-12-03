# motion · 动效短片框架

用 Python 写动效短片。每支片子是一个函数 `frame(c, t)`，画面完全由时间 t 算出来，用 Skia 在进程内绘制：文字、渐变、模糊、遮罩和透视都在这里完成。多个进程并行出帧，原始 RGBA 帧通过管道交给 ffmpeg，按 [motion.yaml](motion.yaml) 一遍导出网页、公众号、视频三类成品。不启动浏览器，也不逐帧截图。需要真正的三维几何时，用 three.js 写一个模块，在 GPU 上渲染一次，缓存成透明 PNG 序列，再当素材合成进来。

仓库里只放框架：引擎、输出规格、给 agent 的 skill。每支具体的片子（场景代码、设计文档、专用素材、3D 模块）都留在本地，不入库（见 [.gitignore](.gitignore)）。

**给 agent**：入口是 [AGENTS.md](AGENTS.md)，完整的流程和约定在 [.claude/skills/motion-film/](.claude/skills/motion-film/SKILL.md)。不管目标是新版本公告、功能演示还是讲解动画，都按这套框架出片；讲什么、什么风格按目标自己定。

## 工作流

```
目标和内容        设计                 场景                          预览                导出  out/（规格写在 motion.yaml）
新闻、功能说明 ──▶ scenes/<名>.md ──▶ scenes/<名>.py             ──▶ out/temp/      ──▶ ffmpeg ┬ web/     1080p、720p 的 WebM
界面、数字         分镜、小节、风格     frame(c, t)：t 的纯函数          联系表、单帧、草稿          ├ wechat/  按小节的 GIF、封面、结尾图
                                      3D：web3d/<名>.js，GPU 渲染一次、缓存                      └ video/   1080p：完整版、按小节的分段
```

1. **目标和内容**：给谁看、放在哪、多长、必须出现什么。SXO 的内容通常来自前端项目 SpatialXomics 的新闻和界面。
2. **设计**：`scenes/<名>.md` 写分镜、小节、视觉语言和占位数据。
3. **场景**：先选风格（skill 的 `styles/`：Apple、Google、亮色融合），再从这种风格的骨架 `assets/templates/<风格>.py` 开始，用它的组件 `motion.styles.<风格>` 画。
4. **预览**：`still --sheet` 出 20 格联系表，`still` 出单帧，`text` 列出全片的字和字号；`example` 出给人看的小样（只渲染改到的那一节）。每次修改先出 example，确认了再导出。
5. **导出**：`render` 按 motion.yaml 出全部成品。同一份时间轴只渲染一遍，所有视频在同一个 ffmpeg 进程里编码；GIF 每节单独渲染，各用自己的调色板。
6. **核对**：`probe` 看规格，`peek` 看成品的画面，特别是每个小节的首尾。

## 技术栈

所有依赖都装在本目录的 `.venv` 里，由 uv 管理，没有任何全局安装。

| 环节 | 依赖 | 作用 |
|---|---|---|
| 绘制 | `skia-python`，和 Chrome 用的是同一个 2D 引擎 | 形状、CSS 渐变、模糊、遮罩、混合模式、透视矩阵、SVG |
| 文字 | `uharfbuzz`（HarfBuzz，Chrome 用的排版引擎）加 Skia | 字形整形和字距、逐字回退到苹方、字间距、中文断行（标点不放在行首）。字形按轮廓绘制，粗细和 Chrome 的 `-webkit-font-smoothing: antialiased` 一致 |
| 编码 | `imageio-ffmpeg`，自带 ffmpeg 9，含 x264、VP9 | 原始帧进入同一个 ffmpeg 进程，同一份时间轴的所有视频一遍写出。视频转成 BT.709 有限范围并写入标注 |
| GIF | 同一个 ffmpeg | 每节两遍渲染：先统计这一节的调色板（最多 256 色），再用它量化，只存每帧变化的矩形 |
| 配置 | `pyyaml` | 读 motion.yaml；写错的键和值在开始渲染之前就报出来 |
| 3D（可选） | three.js 0.187、Natural Earth 陆地轮廓（`web3d/vendor/`，本地文件），加任意 Chromium 内核的浏览器 | 只在场景用到 3D 图层时才启动，渲染一次后读缓存 |
| 数值 | `numpy` | 透视矩阵 |

## 命令

```bash
uv sync                                      # 首次安装
uv run motion still --sheet <名>             # 20 格联系表，一张图看完全片 → out/temp/frames/
uv run motion still <名> 1.5 6.2             # 单帧 → out/temp/frames/
uv run motion text <名>                      # 全片能读到的字：字号、出现时段；字号有几档、最忙的一帧多少字
uv run motion example <名> [节 ...]          # 小样：只渲染这几节，960 宽的 MP4 和联系表 → out/temp/example/
uv run motion shot <网址> assets/<名>/x.png  # 把网页（线上站点、文档、本地前端）截成素材
uv run motion render <名> --draft --open     # 草稿：960×540、30 fps → out/temp/draft/，完成后打开
uv run motion render <名>                    # 出 motion.yaml 里 default 列的几组：web、wechat、video
uv run motion render <名> -p wechat          # 只出一组；多组用逗号：-p web,video
uv run motion gif <名>                       # 只出 GIF
uv run motion probe                          # 列出 out/ 里每个成品的编码、尺寸、帧率、时长、码率和体积
uv run motion peek <文件> [--edges]          # 成品的抽帧联系表，每格标着时间；--edges 只看首尾 0.6 s
```

不写片名时，`render` 和 `gif` 会把 `scenes/` 里的每一支都出一遍。`render`、`gif`、`still`、`text`、`example` 都接受 `--cut 名称`（换一份时间轴，文件名加 `-名称`）；`render`、`gif` 还接受 `--config 文件`（换一份输出配置，比如试参数时不动正式的那份）。

参考用时（10 核 M5，一支 25 s 的 1080p60 片子）：出全部默认成品约 70 s，瓶颈在 VP9；草稿 3 s；联系表首次约 9 s（含 3D 图层），之后 1 s 以内；3D 图层第一次渲染约 9 s，之后读缓存。

## 成品

```
out/
├─ web/      网页 <video>：<名>-1080p.webm、<名>-720p.webm（VP9）
├─ wechat/   公众号：<节>/<名>-<节>.gif（每节一个文件夹），<名>-cover-2.35x1.jpg、<名>-cover-1x1.jpg、<名>-ending.png
├─ video/    1080p H.264：full/<名>-1080p.mp4，sections/<名>-<节>-1080p.mp4
└─ temp/     小样（example）、草稿、单帧、联系表、peek 抽帧图、3D 图层缓存：随时可以删
```

规格都在 [motion.yaml](motion.yaml)，每个键的说明在文件末尾。各平台的限制、GIF 压缩的实测数据和核对清单见 skill 的 [references/outputs.md](.claude/skills/motion-film/references/outputs.md)。

### 网页怎么嵌

`web/` 只出 WebM，两档分辨率靠 `<source media>` 选：窄屏用 720p，其余用 1080p。

```html
<video autoplay muted loop playsinline>
  <source src="<名>-720p.webm"  type="video/webm" media="(max-width: 800px)">
  <source src="<名>-1080p.webm" type="video/webm">
</video>
```

WebM 在 Chrome、Edge、Firefox 和桌面 Safari 16 及以上都能放；iPhone 和 iPad 要 iOS 17.4 及以上（[caniuse](https://caniuse.com/webm)）。要照顾更老的 iOS，就在 web 组里加一行 `codec: h264` 的 MP4，放在最后一个 `<source>`。

### 公众号怎么用

正文里的视频一般要点开才播放，能自动循环的只有 GIF，所以 `wechat/` 按小节放 GIF：每节配文章里讲对应内容的那一段。头条封面用 `cover-2.35x1.jpg`，次条封面和转发卡片用 `cover-1x1.jpg`，文末用 `ending.png`；要放完整视频，用 `video/full/` 里的那条。公众号对 GIF 的限制是单张 10 MB、300 帧、宽 × 高 × 帧数 2 亿，超了导出时会标出来；平台还会再压缩，发布前在手机上预览一遍。

## 目录

```
motion/                 引擎
  timing.py             缓动（cubic-bezier 求解）、弹簧解析解，以及 P()、S()、fade()、typed()
  gfx.py                Skia 绘图：CSS 颜色、盒子（背景、边框、阴影）、CSS 渐变、图层（透明度、模糊、亮度、混合）、
                        遮罩、CSS 3D 透视 css3d()、SVG、图片、噪点，once() 缓存不变的层
  text.py               文字：HarfBuzz 整形、字体回退、字间距、断行，字形按轮廓绘制；use_fonts() 换字体
  data.py               数据图：平台的色标，从截图或导出图反查强度、取聚类分区、掩膜运算，回到原始像素网格，重新上色
  styles/               风格组件：apple.py、google.py、bright.py（tokens 和调好参数的招牌镜头），__init__ 里是官网和字标
  icons.py              重画界面用的线性图标
  three.py              3D 图层：three.js 模块 → GPU 渲染 → 缓存 → 合成
  cli.py                命令行：读 motion.yaml、并行出帧、管道编码、GIF、封面裁切、单帧、联系表、文字清单、核对、peek
motion.yaml             输出规格：web、wechat、video、draft 四组，和具体片子无关
.claude/skills/motion-film/   给 agent 的 skill：流程、风格指南（styles/）、参考资料、各风格的骨架、设计文档模板
AGENTS.md、CLAUDE.md    agent 的入口
web3d/index.html        3D 渲染页：逐帧调用 render(t)，直接从 WebGL 画布取出 PNG 回传
web3d/vendor/           three.js 0.187 和 Natural Earth 陆地轮廓（公有领域），渲染时不访问网络
assets/fonts/           Poppins、JetBrains Mono（OFL 授权）
assets/logo*.svg        SXO 字标：logo.svg 浅底用，logo-dark.svg 深底用

不入库（每支片子自己的）：
scenes/<名>.py          场景代码
scenes/<名>.md          设计文档
assets/<名>/            专用素材
web3d/<名>*.js          3D 模块
out/                    成品和临时文件
```

## 写场景的约定

- `frame(c, t)` 必须是 t 的纯函数：不读真实时间，也不依赖上一帧的状态，随机数用 `hash01()` 这类确定性的。这样才能多进程乱序渲染，任何一帧都能单独出图，GIF 也才能把同一批帧渲染两遍。
- 坐标用设计单位（默认 1280×720），渲染时按输出尺寸缩放。同一个场景既能出草稿，也能出 1080p 成品。
- 缓动统一写 `P(t, 开始, 时长, E.xxx)`，弹簧统一写 `S(t, 开始, 刚度, 阻尼)`。
- 一拍的时间点集中写在 `CUTS` 里，画面代码只引用名字；改节奏只动数字，不碰画面代码。
- 不变的层（背景、静止的界面、画好的数据图）用 `once()`，每个进程只栅格化一次。带模糊的层要给 `bounds`，只算需要的区域。
- 改文案不用手调坐标。文字宽度是实时测的，居中、右对齐和换行会跟着变。
- 片子自己的图放 `assets/<名>/`，用 `image("<名>/x.png")` 取。数据图用 `motion.data` 加工：从平台的截图或导出图取出数据，重新上色、裁切，或以真实数据为蓝本生成（见 skill 的 references/content.md）。
- 颜色、字号、缓动从风格组件里取（`A.TYPE.title`、`A.EASE.enter`），画面代码不写死数字；`motion text` 量出全片实际用到的字号。

## 时间轴和小节

场景可以用 `CUTS` 为同一套画面定义几份时间轴，每一拍一个命名的时间，`use_cut(名称)` 切换。惯例是 `full` 给视频和网页，`gif` 给公众号：更紧凑，省掉可省的步骤，关掉逐帧变化的颗粒。motion.yaml 里每个成品用 `cut` 指定时间轴；场景没有这份时间轴，就用它本来的。命令行的 `--cut` 让所有成品换成另一份，文件名加上 `-名称`。

场景还可以用 `SECTIONS` 定义小节：`[{"name": "1-intro", "from": "节拍", "to": "节拍", "hold": 1.0}]`。`sections: true` 的成品（公众号 GIF、分段视频）每节出一个文件；场景没写小节，就整条算一节，名字是 `all`。起止可以写秒数，也可以写节拍名加偏移（`"upload+0.4"`、`"end-0.2"`、`"duration"`），这样同一份小节在两份时间轴里都能用，改节奏时也会跟着走。小节怎么切才好，见 skill 的 [references/craft.md](.claude/skills/motion-film/references/craft.md)。

## 3D 图层（three.js）

需要真正的三维几何时才用，比如球面、网格、粒子、灯光。倾斜的界面、后仰的卡片只是平面放在透视里，不需要 3D 引擎：`css3d()` 用和 CSS 一样的矩阵在进程内直接画，更快也更清晰。

1. 在 `web3d/<名>.js` 里写一个模块：`export default async function setup({ THREE, renderer, width, height, params })`，返回 `(t) => { …; renderer.render(scene, camera) }`。这个 render(t) 收到的是片子的时间，同样必须是 t 的纯函数。
2. 在场景里写 `layer = Three("<名>", 宽, 高, start=…, end=…, **时间参数)`，然后在 frame 里用 `layer.draw(c, t, x, y, alpha=…)` 画出来。它和图片一样，可以再加模糊、遮罩和透视。
3. 时间参数由场景传入模块，两边不会对不上。场景定义了多份时间轴时，在 `use_cut()` 里一并更新图层的时间窗口和参数。
4. 渲染时自动处理。模块、three.js、尺寸、帧率、时间窗口、时间参数里任何一项变了才会重新渲染，否则直接读 `out/temp/three/`。帧在 GPU 上渲染，PNG 直接从 WebGL 画布取出，不截页面；只在图层出场的时间窗口内、按输出的帧率渲染。

Chromium 的查找顺序是 `$MOTION_CHROME`、`/Applications` 里的 Chrome、Chromium、Edge，然后是 Playwright 下载的 chromium-headless-shell。本机没有装任何一种时，执行 `npx playwright install chromium-headless-shell` 或设置 `MOTION_CHROME`。

## 注意

- 中文靠系统字体渲染。在 Linux 上渲染前要装 Noto Sans CJK SC，程序会按名字自动找到，字形会接近苹方。
- 引擎和 motion.yaml 是所有片子共用的。改它们之前给已有的片子留几张单帧，改完逐像素比较，确认画面没变。
