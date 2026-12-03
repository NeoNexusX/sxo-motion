# 风格

风格和流程分开：流程（SKILL.md）对每支片子都一样，风格是这里一份份独立的指南。一支片子从头到尾只用一种风格。

## 有哪些

| 风格 | 气质 | 适合 | 放在哪 |
|---|---|---|---|
| [Apple](apple.md)（默认） | 暗场里的发光界面：数据自己发光，玻璃卡片，景深，镜头缓慢不停，渐变字面的大版本号 | 版本发布、宣传片、讲新能力 | 视频平台、公众号、深色页面；浅色新闻页也能放，像嵌了一块屏幕 |
| [Google](google.md) | 参考 Material 3 Expressive：浅色色调表面、会变形的大圆角形状、有弹性的空间运动、饱满的色块 | 功能导览、教程、面向更广用户的轻松公告 | 浅色页面、公众号 |
| [亮色融合](bright.md) | Apple 亮色产品页的底子加 Google 的弹性：白底、极淡的极光、浮起的磨砂玻璃窗口、bento 格子、轻轻一弹的胶囊和形状 | 浅色页面上要高级感又要明亮友好的公告、功能介绍 | 浅色新闻页、公众号、网页 |

拿不准就用 Apple。选的时候问：片子放在什么底色的地方？讲的是“很厉害的新能力”（Apple）还是“好上手的功能”（Google）？想要 Apple 的质感又要放在浅色页面里，用亮色融合。

想先看一种风格长什么样，直接渲染它的骨架：

```bash
uv run motion example .claude/skills/motion-film/assets/templates/apple.py   # → out/temp/example/apple.mp4 和联系表
```

## 一份风格指南管什么

| 部分 | 内容 |
|---|---|
| 气质和出处 | 像什么，参考了谁，适合和不适合什么 |
| 颜色 | 底色、文字、强调、数据、第二组，每种给出值和用途 |
| 字 | 片子自己的字四档（`TYPE`），界面里的字（`UI`），字体、字重、字距 |
| 质感 | 表面、光、阴影、颗粒：哪些用、用多少 |
| 版式 | 边距、标题的位置、内容放哪一栏 |
| 动效 | 缓动、弹簧、镜头运动、交叠，每种用在哪 |
| 招牌镜头 | 这种风格最有辨识度的几个镜头，每个对应组件里的函数 |
| 别做的 | 这种风格里最容易做坏的地方 |

每种风格对应三样东西，名字一致：

- `styles/<名>.md`：指南（这里）；
- `motion/styles/<名>.py`：组件，tokens 加调好参数的招牌镜头（`from motion.styles import apple as A`）；
- `assets/templates/<名>.py`：骨架，一支能直接渲染的小片子，演示招牌镜头和场景契约。

## 风格和质量底线

质量底线（SKILL.md）对所有风格都成立：内容要对、一个镜头讲一件事、字号成体系、片尾有官网。风格只决定“怎么好看”，不放宽这些：Apple 风格可以有光晕和渐变字，但一帧里还是只讲一件事，字也还是四档。

反过来，也别为了“克制”把风格做没了。每种风格的招牌镜头就是它的质感来源：Apple 没有景深、流光和共享元素就只剩黑底白字，亮色融合没有极光和浮起的玻璃窗口就只剩一页白纸。

## 加一种新风格

可以参考其他公司公开的设计语言（Microsoft Fluent、IBM Carbon、Airbnb……），学的是视觉语言，不拿它们的字标、专有字体和图片素材。

1. 写 `styles/<名>.md`，按上面那张表的各部分写全，颜色和字号给出具体的值。
2. 写 `motion/styles/<名>.py`：tokens（颜色、`TYPE`、缓动、弹簧）和三到六个招牌镜头的函数，每个函数的文档字符串说清用法；片尾函数 `end_card()` 必须带官网 `SITE`。
3. 写 `assets/templates/<名>.py`：两三拍加片尾，渲染出来看过。
4. 在上面的「有哪些」和 SKILL.md 的风格表里加一行。

## 品牌素材和前端 token

所有风格共用：

- 官网：`sxo.bionet.pro`（`motion.styles.SITE`），每支片子的最后一个画面都要有，写法就是这样，不加 `https://` 和 `www`。
- 字标：`assets/logo.svg`（浅底用）、`assets/logo-dark.svg`（深底用），宽高比 959.1 : 300.7（`motion.styles.LOGO_AR`）。
- 字体：`assets/fonts/` 里有 Poppins（400/500/600）和 JetBrains Mono（400/500），都是 OFL 授权；中文用系统的苹方。要加别的字体，把文件放进 `assets/fonts/<Family>-<字重>.woff2`，并确认授权允许。大厂的专有字体（SF Pro、Google Sans、Söhne……）不用。
- 前端主题在 SpatialXomics 的 `src/assets/daisy-theme.css`，原文是 OKLCH，换成十六进制如下（主题会变，用之前看一眼原文件；换算：OKLCH → OKLab → 线性 sRGB → sRGB）：

| token | 浅色主题 | 深色主题 |
|---|---|---|
| base-100（底色） | `#ffffff` | `#1d232a` |
| base-content（文字） | `#18181b` | `#ecf9ff` |
| primary | `#2a7eff` | `#605dff` |
| secondary | `#00b6d9` | `#f43098` |
| accent | `#fede1c` | `#c6d2ff` |
| neutral | `#605dff` | — |
| success | `#00d390` | `#00d390` |
| warning | `#eeaf00` | — |
| error | `#fe1c55` | — |

- 色标：SpatialXomics 的 `src/shared/viz/colormapLut.ts` 里有 viridis、inferno、magma、hot、gray；`motion.data.COLORMAPS` 里是同样的值。
