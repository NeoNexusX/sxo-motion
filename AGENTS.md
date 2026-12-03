# motion · 给 agent 的入口

这个仓库是一套做动效短片的框架。每支片子是一个 Python 场景 `frame(c, t)`，Skia 出帧，ffmpeg 按 `motion.yaml` 导出网页、公众号、视频三类成品。

**做任何片子之前，先读 [.claude/skills/motion-film/SKILL.md](.claude/skills/motion-film/SKILL.md)。** 流程、质量底线、成品规格和核对清单都在那里；`styles/` 里是独立的风格指南（Apple 默认，还有 Google、亮色融合），`references/` 里是素材来源、动效手法、引擎 API 和平台要点，`assets/templates/` 里是每种风格的骨架。

- 一支片子 = `scenes/<名>.py`（代码）+ `scenes/<名>.md`（设计），可选 `scenes/<名>.audio.py`（画面定稿后的配乐脚本）、`assets/<名>/`（专用素材）、`web3d/<名>*.js`（3D 模块）。这些是具体内容，不入库。
- 讲什么、什么镜头由目标决定；风格从 `styles/` 里选一份，从头到尾只用它的组件（`motion.styles.<风格>`）。
- 内容和素材不限于新闻：新闻只是摘要。产品源码、用户文档、首页图库、线上站点（`uv run motion shot <网址> …` 截图）、网络上的公开数据都可以用，加工后再上画面。
- 每次修改先出小样给用户看：`uv run motion example <名> [节]`，只渲染改到的那一节，几秒钟。画面确认定稿后再配乐：`uv run motion audio <名>` 出音频草稿图（PNG + 交互式 HTML）与带声小样（`-audio.mp4`），确认后再用 `uv run motion render <名>` 导出全套成品（不写片名会把所有片子都重出一遍）。草稿和中间文件都在 `out/temp/`。
- SXO 的每支片子，最后一个画面都要有官网 `sxo.bionet.pro`。
- `motion/`（引擎）和 `motion.yaml`（输出规格）是所有片子共用的，只为通用能力改；改完用同一时刻的单帧确认已有的片子没变。
- 交付前看过画面并完成**颜色与对比度审核**（含 Logo/SVG 渐变完整度、文字对比度、色标方向与数据图色准）：`uv run motion still --sheet <名>`、`uv run motion peek <文件> --edges`。
- 前端项目 SpatialXomics（`~/Desktop/Merge/SpatialXomics`）只读不改。
- 和用户用中文交流，项目文档也用中文。
