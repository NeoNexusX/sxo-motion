# motion · SXO 宣传动效

V0.8 版本公告开头的 25 秒动效，方向是「暗色界面景深」，设计思路见 [DESIGN.md](DESIGN.md)。成片规格是 1920×1080、60 fps、25.00 s，没有音轨。另外用同一套画面剪了一版 15 s 的紧凑版，专门出 GIF。

所有成品的规格都写在 [motion.yaml](motion.yaml) 里：片子分成哪几个小节，以及每个成品的文件名、尺寸、帧率和画质。成品按去处分组：网页、公众号、视频，另有草稿。改输出只改这个文件。

场景是一个 Python 函数 `frame(c, t)`，画面完全由时间 t 算出来，用 Skia 在进程内直接绘制：文字、渐变、模糊、遮罩和透视都在这里完成。多个进程并行出帧，原始 RGBA 帧通过管道交给 ffmpeg 编码，不启动浏览器，也不逐帧截图。需要真正的三维几何时，用 three.js 写一个模块，在 GPU 上渲染一次，缓存成透明 PNG 序列，再当素材合成进来。

这支片子里，输入框、回答卡、工作台、上传和对比两张卡片、片尾都是 Python + Skia；CDN 那一拍的点阵地球是 three.js。两边用同一份时间轴。

## 工作流

```
素材  assets/                     剪辑  scenes/<名>.py                    导出  out/（规格写在 motion.yaml）
  图片  inferno-g.png、kmeans.png ┐    frame(c, t)：t 的纯函数              ┌ web/     网页：1080p 和 720p 的 WebM
  字体  Poppins…（按名字找）       ├──▶ 文字、渐变、模糊、遮罩、        ──▶ ffmpeg ┼ wechat/  公众号：每个小节一个文件夹放 GIF，外加封面和结尾图
  矢量  logo-dark.svg             ┘    CSS 式 3D 透视                      ├ video/   1080p MP4：full/ 完整版，sections/ 按小节切开
  3D    web3d/<名>.js ── three.js，GPU 渲染一次，缓存 ──▶ 当素材合成         └ temp/    临时文件：草稿、单帧、联系表、3D 图层缓存
```

1. **素材**：图片和 SVG 按文件名直接用。Poppins 和 JetBrains Mono 在 `assets/fonts/`，中文按字体名用系统的苹方（PingFang SC）。
2. **剪辑**：在 `scenes/<名>.py` 里写 `frame(c, t)`。每一拍的时间点写在文件顶部的 `CUTS` 里，画面代码只引用这些名字。缓动写 `P()`，弹簧写 `S()`。
3. **预览**：`still` 出单帧，`--sheet` 出 20 格联系表，`render --draft` 出 960×540 的草稿。
4. **导出**：`render` 按 motion.yaml 出片，内部分三步：
   - **视频和图片**：同一份时间轴只渲染一遍，按其中最大的宽度和帧率出帧。所有视频在这一遍里由同一个 ffmpeg 进程一起编码：尺寸小的由 ffmpeg 缩小，帧率低的由它抽帧，按小节切开的按帧号截出各自那一段。封面和结尾图取同一批渲染里的帧，裁切、缩放后保存。
   - **GIF**：每个 GIF 按自己的时间轴、宽度和帧率单独渲染，每个小节一个文件。每节渲染两遍：第一遍统计这一节自己的调色板，第二遍用它量化。
   - **核对**：每个文件写完就列出编码、尺寸、帧率、码率和体积。GIF 超出配置里写的上限（体积、帧数、像素）时会标出来。

   `gif` 命令只出 GIF。不是成品的东西（草稿、单帧、联系表、3D 图层缓存、GIF 调色板）都在 `out/temp/`，随时可以删。

## 技术栈

所有依赖都装在本目录的 `.venv` 里，由 uv 管理，没有任何全局安装。

| 环节 | 依赖 | 作用 |
|---|---|---|
| 绘制 | `skia-python`，和 Chrome 用的是同一个 2D 引擎 | 形状、CSS 渐变、模糊、遮罩、混合模式、透视矩阵、SVG |
| 文字 | `uharfbuzz`（HarfBuzz，Chrome 用的排版引擎）加 Skia | 字形整形和字距、逐字回退到苹方、字间距、中文断行（标点不放在行首）。字形按轮廓绘制，粗细和 Chrome 的 `-webkit-font-smoothing: antialiased` 一致 |
| 编码 | `imageio-ffmpeg`，自带 ffmpeg 9，含 x264、VP9、WebP | 原始帧进入同一个 ffmpeg 进程，同一份时间轴的所有视频一遍写出。视频转成 BT.709 有限范围并写入标注 |
| GIF | 同一个 ffmpeg | 每节两遍渲染：先从这一节的所有帧统计一张调色板（最多 256 色），再用它量化，只存每帧变化的矩形。可选首尾淡入淡出、末帧停留 |
| 配置 | `pyyaml` | 读 motion.yaml；写错的键和值在开始渲染之前就报出来 |
| 3D（可选） | three.js 0.187、Natural Earth 陆地轮廓（`web3d/vendor/`，本地文件），加任意 Chromium 内核的浏览器 | 只在场景用到 3D 图层时才启动，渲染一次后读缓存 |
| 数值 | `numpy` | 透视矩阵、素材生成 |

## 命令

```bash
uv sync                                    # 首次安装
uv run motion render                       # 出 motion.yaml 里 default 列的几组：web、wechat、video → out/
uv run motion render -p wechat             # 只出一组；多组用逗号：-p web,video
uv run motion render --draft --open        # 草稿：960×540、30 fps → out/temp/draft/，完成后打开
uv run motion gif                          # 只出 GIF
uv run motion still 4 9.7 13.5 20.8        # 单帧 → out/temp/frames/
uv run motion still --sheet                # 20 格联系表，一张图看完全片
uv run motion probe                        # 列出 out/ 里每个成品的编码、尺寸、帧率、时长、码率和体积
uv run motion assets                       # （可选）从 CDN 重新生成 inferno-g.png、kmeans.png
```

`render`、`gif` 还接受 `--cut 名称`（所有成品换成另一份时间轴，见下面「两份时间轴」）和 `--config 文件`（换一份配置，比如试参数时不动正式的那份）。`still` 也接受 `--cut`。

本机 M5（10 核）实测：

| 任务 | 用时 |
|---|---|
| `render`（默认三组）：1500 帧 1080p60，7 路视频同时编码（2 路 WebM，完整版和 4 个小节的 MP4），加 3 张图和 4 段 GIF | 约 70 s |
| 地球图层首次渲染：448 帧 1290×1290 | 9 s，之后读缓存 |
| 公众号 4 段 GIF：640 宽、20 fps | 2 s（它的地球图层首次渲染另需 3 s） |
| 草稿：750 帧 960×540、30 fps | 3 s |
| 20 格联系表 | 首次 9 s（含它那份小尺寸的地球图层），之后 1 s 以内 |

| 文件（在 `out/` 下） | 规格 | 体积 |
|---|---|---|
| `web/v08-opener-1080p.webm` | VP9 CRF 44，1080p60 | 2.7 MB |
| `web/v08-opener-720p.webm` | VP9 CRF 44，720p60 | 1.2 MB |
| `wechat/1-agent/v08-opener-1-agent.gif` 等 4 个小节 | 640×360、20 fps、128 色有序抖动，末帧多停 1 s（片尾 1.5 s） | 3.1 / 3.5 / 1.7 / 0.6 MB |
| `wechat/v08-opener-cover-2.35x1.jpg` | 头条封面，1080×460 | 37 KB |
| `wechat/v08-opener-cover-1x1.jpg` | 次条封面、转发卡片，900×900 | 53 KB |
| `wechat/v08-opener-ending.png` | 结尾图：片尾那一帧，1080×608 | 370 KB |
| `video/full/v08-opener-1080p.mp4` | H.264 CRF 18，1080p60，25 s | 13.5 MB |
| `video/sections/v08-opener-1-agent-1080p.mp4` 等 4 个小节 | 同上，从完整版里按小节切出，首尾 0.3 s 淡入淡出 | 2.0 / 7.0 / 2.7 / 0.7 MB |

## GIF 怎么压小

**为什么大。** GIF 每帧只有 256 色，而且是无损压缩。片子里离子图的噪点纹理一直在镜头横移中变化，柔和大渐变上的抖动噪点也逐帧不同，所以几乎每一帧都要整幅重新编码。作为对比，25 s 的网页版 MP4 才 4.6 MB。

**能调的地方。** 下面是公众号那 4 节（640 宽）的实测，每次只改一项（分段点后来微调过，比例不变）。基准是 256 色、bayer 4、20 fps，合计 12.3 MB：

| 做法 | 体积 | 代价 |
|---|---|---|
| 缩小宽度 | 大致和像素数成正比：720 宽比 640 宽大 25% | 细节变少。不过手机上文章正文只有约 340 个 CSS 像素宽 |
| 颜色 256 → 128（当前） | −23% | 放大两倍才看得出 |
| 颜色 256 → 64 | −41% | 辉光边缘出台阶，聚类的颜色开始偏 |
| 帧率 20 → 12.5 | −31% | 略卡 |
| 帧率 20 → 10 | −45% | 明显卡 |
| 换成误差扩散 sierra2_4a | +12%（合计 13.8 MB）。1280 宽时差得更多：bayer 5 比误差扩散小 36% | 换来最平滑的渐变；bayer 在最平缓的暗部渐变里有细网格纹 |
| bayer_scale 4 → 5 | −7% | 网格更粗，地球辉光里有一圈圈色带 |
| 去掉首尾淡入淡出 | −8% | 循环播放时接缝会跳 |
| `stats: diff` | −4% | 不动的背景颜色略差 |
| 拆成几段（不加淡入淡出和停留，首尾相接） | 合计 +18%：整段一张 7.9 MB，4 段合计 9.4 MB | 换来的是单个文件小（最大一段 3.7 MB），能配着正文分开放 |

公众号这组的当前设置（bayer 4、128 色、20 fps、淡入淡出、末帧停留）4 节合计 8.9 MB，最大一节 3.5 MB。还要更小，先把帧率降到 12.5（约少 30%，每节都能到 3 MB 以内），再考虑 64 色。

误差扩散抖动下减颜色几乎没用（256 → 128 色只小 8%），因为它的噪点每帧都在变。在误差扩散下，时域降噪、轻微模糊、预先粗量化也都试过，体积不减反增。

要小体积又要高清，应该用视频。网页这种能自动播放视频的地方不建议用 GIF；GIF 只留给不能自动播放视频的地方，比如公众号正文。

## 公众号怎么发

公众号正文里的视频一般要点开才播放，播完也不循环；能在正文里自动循环播放的是 GIF。所以 `out/wechat/` 按小节分文件夹，每个文件夹里是这一节的 GIF：

| 放在哪 | 文件（在 `out/` 下） | 说明 |
|---|---|---|
| 头条封面 | `wechat/v08-opener-cover-2.35x1.jpg` | 2.35:1，1080×460 |
| 次条封面、转发卡片 | `wechat/v08-opener-cover-1x1.jpg` | 1:1，900×900 |
| 正文里讲到对应功能的地方 | `wechat/1-agent/` 至 `wechat/4-end/` 里的 GIF | 1-agent 配 AI Agent，2-roi 配 ROI 和 KMeans，3-cdn 配上传上限和 CDN 加速，4-end 是片尾动画 |
| 文末 | `wechat/v08-opener-ending.png` | 结尾图：片尾那一帧（V0.8 和三个数字），静态 |
| 需要完整视频时 | `video/full/v08-opener-1080p.mp4` | 上传到素材库，或在编辑器里插入视频。平台会重新转码，所以给它高画质的源 |

公众号对 GIF 的限制：单张 10 MB 以内（从别处复制粘贴进编辑器是 3 MB），不超过 300 帧，宽 × 高 × 帧数不超过 2 亿。过宽的 GIF 会被平台压到 640 宽，二次缩放会让抖动图案出摩尔纹，所以直接出 640 宽。这些是第三方整理和实测经验，官方没有成文的规范，可能会变（[计育韬：新媒体端 GIF 压缩](https://blog.csdn.net/Marshall8731/article/details/131700462)、[公众号图片上传压缩规则](https://github.com/tofrankie/blog/issues/321)）。配置里的 `max_mb`、`max_frames`、`max_pixels` 按这几个值检查，超了会在输出里标出来。

平台对 GIF 还会再压缩，规则不公开，偶尔会偏色。发布前在手机上预览一遍。

## 网页怎么嵌

`web/` 只出 WebM，两档分辨率靠 `<source media>` 选：窄屏用 720p，其余用 1080p。

```html
<video autoplay muted loop playsinline>
  <source src="v08-opener-720p.webm"  type="video/webm" media="(max-width: 800px)">
  <source src="v08-opener-1080p.webm" type="video/webm">
</video>
```

WebM 在 Chrome、Edge、Firefox 和桌面 Safari 16 及以上都能放；iPhone 和 iPad 要 iOS 17.4 及以上（2024 年 3 月），更老的 iOS 放不了（[caniuse](https://caniuse.com/webm)）。需要兜底时，在 web 组里加一行 `codec: h264` 的 MP4，放在最后一个 `<source>`。

## 目录

```
motion/                引擎
  timing.py            缓动（cubic-bezier 求解）、弹簧解析解，以及 P()、S()、fade()、typed()
  gfx.py               Skia 绘图：CSS 颜色、盒子（背景、边框、阴影）、CSS 渐变、图层（透明度、模糊、亮度、混合）、
                       遮罩、CSS 3D 透视 css3d()、SVG、图片、噪点，once() 缓存不变的层
  text.py              文字：HarfBuzz 整形、字体回退、字间距、断行，字形按轮廓绘制
  three.py             3D 图层：three.js 模块 → GPU 渲染 → 缓存 → 合成
  cli.py               命令行：读 motion.yaml、并行出帧、管道编码、GIF 分段、封面裁切、单帧、联系表、核对
scenes/
  v08-opener.py        V0.8 开头：S1 输入框 / 转场 / S2 回答 / S3 ROI 与 KMeans / S4 上传与 CDN / S5 片尾
web3d/
  index.html           3D 渲染页：逐帧调用 render(t)，直接从 WebGL 画布取出 PNG 回传
  globe.js             点阵地球：上传脉冲、源站分发到 CDN 边缘、一长一短两道打开弧线
  vendor/              three.js 0.187 和 Natural Earth 陆地轮廓（公有领域），渲染时不访问 CDN
assets/                inferno-g.png、kmeans.png、logo.svg（网站字标）、logo-dark.svg（暗色字标）、fonts/（OFL 授权）
motion.yaml            导出配置：小节，以及每组成品的文件名、尺寸、帧率、画质
out/                   渲染结果（不入库）：web/、wechat/、video/ 是成品
  temp/                临时文件，随时可以删：draft/ 草稿、frames/ 单帧和联系表、three/ 3D 图层缓存（1080p 的地球约 215 MB）
```

## 写场景的约定

- `frame(c, t)` 必须是 t 的纯函数：不读真实时间，也不依赖上一帧的状态。这样才能多进程乱序渲染，任何一帧都能单独出图，GIF 也才能把同一批帧渲染两遍。
- 坐标用 1280×720 的设计单位，渲染时按输出尺寸缩放。同一个场景既能出草稿，也能出 1080p 成品。
- 缓动统一写 `P(t, 开始, 时长, E.xxx)`，弹簧统一写 `S(t, 开始, 刚度, 阻尼)`。
- 一拍的时间点集中写成常量，改节奏只动 `CUTS` 里的数，不碰画面代码。
- 不变的层（氛围光、暗角、虚化背景）用 `once()`，每个进程只栅格化一次。带模糊的层要给 `bounds`，只算需要的区域。
- 改文案不用手调坐标。文字宽度是实时测的，居中、右对齐和换行会跟着变。
- 左上角的标题用 `captions()`：每个节拍一行浅蓝的标签加大标题。换标题时旧标题在遮罩里向上滚出，新标题从下面滚进来，两层字不会叠在一起。标签的字号、颜色和位置在 `KICK` 里。

## 两份时间轴

场景顶部的 `CUTS` 为同一套画面定义了几份时间轴，每一拍一个命名的时间。`use_cut(名称)` 切换，命令行用 `--cut`。

| 时间轴 | 时长 | 用途 | 和完整版的差别 |
|---|---|---|---|
| `full` | 25 s | 网页、视频、封面和结尾图 | — |
| `gif` | 15 s | 公众号 GIF | 动作略快，停留短；去掉「减去」这一步，画完椭圆直接进 KMeans；关闭胶片颗粒 |

完整版里，每一拍都是进场、动作、停留三段，停留 0.6–1.2 s，让观众读完再进入下一拍。25 s 版即使把停留全部删掉，动作本身也大约需要 18 s，所以 15 s 的 GIF 必须是更紧凑的一版剪辑。

GIF 版关闭颗粒，是因为 256 色下逐帧变化的颗粒会变成满屏抖动噪点，既难看又让体积暴涨。量化时的抖动代替了颗粒的作用，把色带抖散。

每个成品在 motion.yaml 里用 `cut` 指定自己的时间轴，默认 `full`。命令行的 `--cut` 会让所有成品换成另一份，文件名加上 `-名称`，不覆盖原来的文件。例如 `motion gif --cut full` 生成 `out/wechat/1-agent/v08-opener-full-1-agent.gif` 等。

配置里的时间（小节的起止、封面取哪一刻）可以写秒数，也可以写 `CUTS` 里的节拍名，可带偏移：`rack`、`upload+0.4`、`end-0.2`、`duration`。`(开始, 时长)` 形式的节拍取开始时刻。写节拍名的好处是，同一份小节在 25 s 的完整版和 15 s 的 GIF 版里都能用；以后在 `CUTS` 里改节奏，分段点也会自动跟着走。

## 3D 图层（three.js）

需要真正的三维几何时才用，比如球面、网格、粒子、灯光。倾斜的工作台、后仰的输入框只是平面放在透视里，不需要 3D 引擎：`gfx.css3d()` 用和 CSS 一样的矩阵在进程内直接画，更快也更清晰。

1. 在 `web3d/<名>.js` 里写一个模块：`export default async function setup({ THREE, renderer, width, height, params })`，返回 `(t) => { …; renderer.render(scene, camera) }`。这个 render(t) 收到的是片子的时间，同样必须是 t 的纯函数。
2. 在场景里写 `layer = Three("<名>", 宽, 高, start=…, end=…, **时间参数)`，然后在 frame 里用 `layer.draw(c, t, x, y, alpha=…)` 画出来。它和图片一样，可以再加模糊、遮罩和透视。
3. 时间参数由场景传入模块。`web3d/globe.js` 里的上传、分发、打开的时刻，都来自 `scenes/v08-opener.py`，两边不会对不上。场景定义了多份时间轴时，在 `use_cut()` 里一并更新图层的时间窗口和参数。
4. 渲染时自动处理。模块、three.js、尺寸、帧率、时间窗口、时间参数里任何一项变了才会重新渲染，否则直接读 `out/temp/three/`。帧在 GPU 上渲染，PNG 直接从 WebGL 画布取出，不截页面。地球图层只在它出场的时间窗口内、按输出的帧率渲染。

Chromium 的查找顺序是 `$MOTION_CHROME`、`/Applications` 里的 Chrome、Chromium、Edge，然后是 Playwright 下载的 chromium-headless-shell。本机没有装任何一种时，执行 `npx playwright install chromium-headless-shell` 或设置 `MOTION_CHROME`。

## 注意

- 画面里的数据是占位，集中在 `scenes/v08-opener.py` 顶部：问答、候选代谢物、数据集名、上传文件的大小（84.3 GB）。地球上的节点位置也是示意的。详见 DESIGN.md「发布前要处理的」。
- 中文靠系统字体渲染。在 Linux 上渲染前要装 Noto Sans CJK SC，程序会按名字自动找到，字形会接近苹方。
