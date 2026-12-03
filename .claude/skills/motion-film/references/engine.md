# 引擎速查

写场景时查这里。函数都能从 `motion` 直接导入：`from motion import P, S, E, box, layer, text, ...`；3D 图层从 `motion.three` 导入。

- [场景契约](#场景契约)
- [时间](#时间)
- [绘图](#绘图)
- [文字](#文字)
- [数据图](#数据图)
- [风格组件和图标](#风格组件和图标)
- [3D 图层](#3d-图层)
- [命令](#命令)
- [性能](#性能)

## 场景契约

`scenes/<名>.py` 由引擎当作模块导入，每个渲染进程各导入一次。模块里这些名字有特殊含义：

| 名字 | 是否必需 | 含义 |
|---|---|---|
| `SIZE` | 否，默认 `(1280, 720)` | 画布的设计单位，也决定画面比例。渲染时按输出宽度等比缩放 |
| `FPS` | 否，默认 60 | 视频的帧率（GIF 用配置里自己的帧率） |
| `DURATION` | 是 | 片长，秒。`use_cut()` 切时间轴时要一起改 |
| `frame(c, t)` | 是 | 在 Skia 画布 `c` 上画出第 t 秒的整幅画面，单位是设计单位 |
| `CUTS` | 否 | 几份时间轴：`{"full": {...}, "gif": {...}}`，每份是「节拍名 → 时刻，或 (开始, 时长)」 |
| `use_cut(name)` | 有 CUTS 时必需 | 切换时间轴：重设当前节拍和 `DURATION`，用了 3D 图层的话一起改图层的时间窗口和参数 |
| `SECTIONS` | 否 | 小节：`[{"name": "1-intro", "from": "节拍", "to": "节拍", "hold": 1.0}]`，`from` 默认 0，`to` 默认片尾 |

- `frame` 只能由 t 决定画面。引擎会乱序、跨进程出帧，GIF 还要把同一批帧渲染两遍；一旦读了真实时间、依赖上一帧或用了真随机，画面就会抖、会不一致。
- 惯用写法：`T = SimpleNamespace(**CUTS["full"])`，画面代码只读 `T.xxx`；`use_cut` 里 `global T, DURATION` 重新赋值。
- 节拍名可以写在 SECTIONS、配置的 `from` / `to` / `t` 里：`"rack"`、`"upload+0.4"`、`"end-0.2"`、`"duration"`。`(开始, 时长)` 形式的节拍取开始时刻。
- 画幅不是 16:9 也可以（竖屏 `(720, 1280)`、方形 `(1080, 1080)`），但 motion.yaml 里的 `width` 是横向像素，要另配一组合适的宽度（见 outputs.md）。
- `scenes/` 里以 `_` 开头的文件不当作片子。

## 时间

| 函数 | 作用 |
|---|---|
| `P(t, t0, d, e=E.inOutCubic)` | 从 t0 开始、持续 d 秒的补间进度 0→1，已经过缓动 |
| `S(t, t0, k=260, c=26)` | 从 t0 开始的弹簧 0→1，k 是刚度，c 是阻尼；阻尼比 c/(2√k) 小于 1 会冲过 1 再回来 |
| `E.linear`、`E.outCubic`、`E.outQuart`、`E.outQuint`、`E.outExpo`、`E.inCubic`、`E.inExpo`、`E.inOutCubic`、`E.inOutSine`、`E.inOutQuint`、`E.m3Std`、`E.m3Decel` | CSS cubic-bezier 缓动 |
| `bezier(x1, y1, x2, y2)` | 自定义缓动，和 CSS 的 cubic-bezier() 一样 |
| `fade(t, a, b, d=0.12)` | a 时淡入、b 时淡出 |
| `bump(t, t0, d)` | 0→1→0，按压反馈 |
| `typed(s, n)` | 打字机：s 的前 n 个字 |
| `clamp(x, a=0, b=1)`、`lerp(a, b, p)` | 常用工具 |
| `hash01(n)` | 确定性的伪随机，0..1。颗粒抖动、错落的延迟都用它 |

## 绘图

单位都是设计单位。颜色写 CSS 字符串：`"#7fb0ff"`、`"rgba(255,255,255,.08)"`、`"transparent"`，或者 `(r, g, b, a)`。不支持 `oklch()`，前端的 token 先换成十六进制（styles/README.md 里有换好的）。

| 函数 | 作用 |
|---|---|
| `paint(fill, shader, alpha, stroke, blend, effect, blur)` | 生成 skia.Paint；`stroke` 是线宽，`blend` 是 skia.BlendMode |
| `box(c, x, y, w, h, r, bg, shader, border=(宽, 色), shadow=(dx, dy, 模糊, 扩展, 色), alpha)` | CSS 盒子：背景、内描边、外阴影 |
| `rrect(x, y, w, h, r)` | 圆角矩形，r 可以是四个角 `(左上, 右上, 右下, 左下)` |
| `linear_gradient(x, y, w, h, angle, stops)` | CSS 线性渐变，stops = `[(色, 位置0..1), ...]` |
| `radial_gradient(cx, cy, rx, ry, stops)` | 椭圆径向渐变 |
| `conic_gradient(cx, cy, start, stops)` | 锥形渐变，位置用角度（流光描边） |
| `with layer(c, alpha, blur, brightness, saturate, blend, bounds):` | 编组：透明度、滤镜、混合模式。有模糊时给 `bounds=(左, 上, 右, 下)`，只算需要的区域 |
| `with masked(c, bounds) as mask:` … `with mask():` … | 遮罩：先画内容，再在 `mask()` 里画遮罩的形状（用它的不透明度） |
| `c.concat(css3d(ox, oy, perspective(1200), rotateX(20), translate(x, y, z), scale(k)))` | CSS 3D 变换：把平面放进透视。`rotateY`、`rotateZ` 也有 |
| `image(name)`、`draw_image(c, img, x, y, w, h, alpha, sampling, blend)` | 图片，路径相对 `assets/`；片子自己的图放 `assets/<名>/`，写 `image("<名>/x.png")` |
| `draw_svg(c, src, x, y, w, h, col, alpha)` | SVG 文件名或 SVG 字符串；`col` 替换 `currentColor`（图标换色） |
| `raster(w, h, draw, scale, pad)` | 把一段绘制画成图片；`draw_image(c, img, -pad, -pad, w + 2*pad, h + 2*pad)` 画回来 |
| `once(key, w, h, draw)` | raster 加缓存：每个进程按 key 只画一次，给不变的层用 |
| `noise_tile(size, freq, octaves, alpha, scale)` | 可平铺的噪点图（胶片颗粒） |
| `color(c)`、`fade_color(c, a)` | 颜色转换、乘透明度 |
| `gfx.DPR`、`gfx.NEAREST`、`gfx.LINEAR`、`gfx.MIPMAP` | 当前每个设计单位的像素数、采样方式 |

Skia 本身的 API 都能直接用：`c.save()`、`c.translate()`、`c.scale()`、`c.rotate()`、`c.clipRect()`、`skia.Path`、`c.drawPath()`、`skia.DashPathEffect` ……

## 文字

| 函数 | 作用 |
|---|---|
| `text(c, x, y, s, size, weight=400, color="#fff", mono=False, ls=0.0, align="left", paint=None)` | 单行，y 是基线，x 按 align 是左 / 中 / 右边缘；返回宽度。`paint` 可以是渐变（文字填渐变） |
| `measure(s, size, weight=400, mono=False, ls=0.0)` | 单行的宽度 |
| `rich(c, x, y, runs, width=None, lh=1.5, alpha=None)` | 多种样式混排，自动换行（中文标点不放行首）。runs 是 `(文字, 字号, 字重, 颜色, mono, 字距, 基线偏移)`；`alpha(i)` 按字符序号给透明度，可做流式出字 |
| `use_fonts(sans=None, mono=None)` | 换这支片子的字体：`assets/fonts/<Family>-<字重>.woff2` 里的，或系统装了的。在场景文件顶部调用 |

默认字体：英文 Poppins，等宽 JetBrains Mono，中文逐字回退到苹方（Linux 上装 Noto Sans CJK SC）。字形按轮廓画，粗细和 Chrome 的 `-webkit-font-smoothing: antialiased` 一致，放进 3D 透视也清楚。字号单位是设计单位，`ls` 是字距（设计单位，负数收紧）。

`uv run motion text <名>` 会把全片画过的字都列出来：每段字在屏幕上的字号（缩放之后、按设计单位算）、能读到的时段、是否渐变填充或加了字距，并汇总字号有几档、哪几档挨得太近、最忙的一帧有多少字。它按时间抽样重画一遍，只记录 `text()` 和 `rich()` 画出的字；画进 3D 图层、SVG 和图片里的字不在其中。透明度按 `layer()` 的 `alpha` 一层层乘上去，0.5 以上才算能读。

## 数据图

`from motion.data import intensity, regions, grid, colorize, fill_holes, erode, outline, mask_image, pixels, lut, COLORMAPS`。用来把平台的数据加工成片子要的样子，或者以真实数据为蓝本生成新图。为什么要这样做、要核对什么，见 content.md「数据图」。

| 函数 | 作用 |
|---|---|
| `pixels(src)` | 图片的 RGBA 数组 `(高, 宽, 4)`；src 是 `assets/` 下的文件名或 skia.Image。裁切就是数组切片：`pixels(...)[上:下, 左:右]` |
| `intensity(src, cmap="inferno", bg=None)` | 彩色离子图（导出或截图）→ 每个像素的强度 0..1，按它所用色标里最近的颜色反查。组织外是 NaN：透明的像素，以及和背景色 `bg`（比如白页面的 `(255, 255, 255)`）相差 30 以内的像素 |
| `regions(src, bg=None, n=None, tol=24)` | 聚类图（每个区域一种颜色）→ 每个像素的区域编号，0 是最大的区域，组织外是 −1。只在颜色平坦的地方找区域色，所以截图和 JPEG 边上的混合色、压缩噪声不会变成新的区域；`n` 是聚类数 |
| `grid(a, w, h)` | 按最近的像素把数组（强度或区域）重采样成 w × h：回到数据集自己的像素网格，生成的图才是真实大小的方块像素 |
| `colorize(v, cmap="inferno", gamma=1.0)` | 强度 0..1（NaN 表示没有组织）→ skia.Image，组织外透明。用 `draw_image(..., sampling=gfx.NEAREST)` 画，每个像素都是清楚的方块 |
| `fill_holes(m)` | 组织掩膜连同内部的空腔：只有从图的四边连过来的空白才算组织外。算“边缘”之前先做这一步，不然血管、内腔的边也会被当成切片的边缘 |
| `erode(m, n)`、`outline(m, n)` | 掩膜往里收 n 个像素；掩膜最外面 n 个像素（轮廓）。切片的边缘一圈：`m & ~erode(fill_holes(m), n)` |
| `mask_image(m, col)` | 掩膜 → 一种颜色的图，没设的地方透明；区域的叠色和轮廓线用它，和数据图用同一个矩形、`gfx.NEAREST` 画 |
| `lut(cmap)`、`COLORMAPS` | 平台的色标（viridis、inferno、magma、hot、gray，和 `colormapLut.ts` 一致）插成 256 色 |

```python
import numpy as np
from motion.data import colorize, grid, intensity, regions

v = intensity("<名>/ion.png", "inferno", bg=(255, 255, 255))      # 真实离子图的强度
lab = grid(regions("<名>/kmeans.png", bg=(255, 255, 255)), 250, 129)  # 真实聚类的分区，回到原始像素网格
real = grid(v, 250, 129)
base = np.full(lab.shape, np.nan)
for k in range(lab.max() + 1):                                     # 每个分区的强度取真实离子图在那里的均值
    base[lab == k] = np.nanmean(real[lab == k])
gen = np.clip(base * np.random.default_rng(7).lognormal(0, 0.3, lab.shape), 0, 1)  # 固定种子的像素噪声
ION = colorize(gen, "viridis")                                     # 模块里算一次，frame() 里只画
```

结果都是确定的：同样的输入、同样的种子，每个进程算出来都一样。在模块顶层算一次（或者用 `functools.cache`），`frame()` 里只负责画。

## 风格组件和图标

每份风格指南（`styles/<名>.md`）对应一个组件模块，里面是这种风格的 tokens 和调好参数的招牌镜头。场景选一个导入，颜色、字号、缓动都从它取：

```python
from motion.styles import apple as A      # 或 google as G、bright as B
text(c, 70, 144, "标题", A.TYPE.title, 600, A.FG)
A.card(c, t, 70, 250, 600, 176, body, T.in_, T.out)
```

| 模块 | tokens | 招牌镜头 |
|---|---|---|
| `motion.styles.apple` | `BG`、`FG`、`MUTED`、`ACCENT`、`KICKER`、`SELECT`、`ALERT`、`OK`、`TYPE`、`UI`、`EASE`、`POP`、`SETTLE` | `stage`、`glows`、`data_light`、`grain`、`vignette`、`logo`、`glass`、`halo`、`card`、`bar`、`plane`、`glow`、`captions`、`typewriter`、`hero`、`end_card` |
| `motion.styles.google` | `SURFACE*`、`ON*`、`PRIMARY*`、`SECONDARY*`、`TERTIARY*`、`ERROR*`、`TYPE`、`SPRING`、`SHAPES` | `surface`、`shape`、`shape_path`、`pop`、`container`、`grow`、`chip`、`bubble`、`segmented`、`headline`、`logo`、`end_card` |
| `motion.styles.bright` | `BG`、`TILE`、`TILE2`、`INK`、`GRAY`、`GRAY2`、`ACCENT`、`RED`、`GREEN`、`TONAL`、`AURORA`、`GRADIENT`、`TYPE`、`UI`、`EASE`、`SPRING`、`SHADOW` | `stage`、`aurora`、`logo`、`rise`、`pop`、`popped`、`leaving`、`push`、`headline`、`eyebrow`、`line`、`tile`、`tile_in`、`glass`、`chip`、`bubble`、`avatar`、`segmented`、`shape`、`end_card` |
| `motion.styles` | `SITE`（官网 `sxo.bionet.pro`）、`LOGO_AR` | 三个 `end_card()` 都已经带上官网 |

每个函数的用法写在它的文档字符串里（`help(A.plane)`）；什么时候用、用多少看风格指南。组件都按 1280×720 的舞台写。

重画界面用的线性图标：`from motion.icons import icon`，`icon(c, "check", x, y, 16, 颜色)`。`motion.icons.ICONS` 里有 rect、ellipse、lasso、poly、collect（ROI 工具），check、send、upload、file、zap、search、layers、spark、info、tune、close，以及箭头 chev、down、up、right；也可以直接传 SVG 字符串。

## 3D 图层

需要真正的三维几何时才用（球面、网格、粒子、灯光）。

```python
from motion.three import Three

ORB = Three("orb", 860, 860, start=8.0, end=12.9, pulse=10.1)  # web3d/orb.js；尺寸是设计单位，时间是片子的秒

def frame(c, t):
    if ORB.active(t):
        ORB.draw(c, t, 640 - 430, 360 - 430, alpha=0.9)  # 可以再套 layer() 加模糊、遮罩、透视
```

模块 `web3d/<名>.js`：`export default async function setup({ THREE, renderer, width, height, params })`，返回 `(t) => { …; renderer.render(scene, camera) }`。render(t) 收到的是片子的时间，同样必须只由 t 决定。关键字参数原样传进 `params`，所以时间点由场景定、两边对得上。

第一次用时启动无头 Chromium，在 GPU 上逐帧渲染成透明 PNG，缓存在 `out/temp/three/`；模块、three.js、尺寸、帧率、时间窗口、参数任何一项变了才重渲。用了 CUTS 的话，在 `use_cut()` 里同步改 `ORB.start`、`ORB.end`、`ORB.params`。Chromium 的查找顺序：`$MOTION_CHROME`，`/Applications` 里的 Chrome、Chromium、Edge，Playwright 下载的 chromium-headless-shell。

## 命令

```bash
uv run motion still --sheet <名>                 # 20 格联系表 → out/temp/frames/
uv run motion still <名> 1.5 6.2 [--width 1920]  # 单帧
uv run motion text <名> [--fps 10]                # 全片的字：字号几档、最忙的一帧、每段字的时段
uv run motion example <名> [节 ...] [--from 起 --to 止]  # 给用户看的小样：MP4 和联系表 → out/temp/example/
uv run motion audio <名> [--cut full] [--open]    # 画面定稿后配乐：WAV、DAW 草稿图 PNG/HTML 与带声小样
uv run motion shot <网址> assets/<名>/<图>.png [--width 1440]  # 把网页截成素材（无头 Chromium）
uv run motion render <名> --draft [--open]       # 草稿 → out/temp/draft/
uv run motion render <名> [-p web,wechat,video]  # 成品，规格见 motion.yaml
uv run motion gif <名>                            # 只出 GIF
uv run motion probe                               # 列出 out/ 里所有成品的规格和体积
uv run motion peek <文件> [--n 12] [--edges]      # 成品的抽帧联系表 → out/temp/peek/
```

`example` 只渲染要看的那一段：不写节名就是全片，写了节名每节出一条，`--from`、`--to` 指定任意一段（秒数或节拍名）。默认 960 宽、30 fps，`--width`、`--fps` 可改；每条 MP4 旁边有一张 10 格的联系表，取自同一批帧。一节通常一两秒就出来，所以每次修改先出它给用户看，确认后再 `render`。

`shot` 用 3D 图层的那个 Chromium 打开网页，等页面脚本跑完（`--wait` 毫秒的虚拟时间），按 `--width` × `--height` 的视口、`--scale` 倍像素截图：线上站点、文档页、本地跑起来的前端都行。`example` 也接受场景文件的路径，`uv run motion example .claude/skills/motion-film/assets/templates/apple.py` 就是渲染风格骨架看效果。

`render`、`gif`、`still`、`text`、`example` 都接受 `--cut 名称`（换一份时间轴，文件名加 `-名称`）；`render`、`gif` 还接受 `--config 文件`（换一份输出配置）和 `-p`（选几组成品）。不写片名时 `render` 会出 `scenes/` 里的每一支。

## 性能

在 10 核的机器上，一支 25 s 的 1080p60 片子出全部默认成品大约 70 s。出帧明显变慢时，通常是这几个原因：

- 每帧都在重新栅格化一个不变的大图层：改用 `once()`。
- 模糊层没给 `bounds`：模糊按整个画布算。
- 每帧都在做大半径模糊：先 `raster()` 到低分辨率再放大（模糊本来就不需要高分辨率），或者缓存起来。
- 3D 图层每换一种尺寸或帧率都要重渲一次，第一次会慢，之后读缓存。
