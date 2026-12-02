# motion · 给 agent 的入口

这个仓库是一套做动效短片的框架。每支片子是一个 Python 场景 `frame(c, t)`，Skia 出帧，ffmpeg 按 `motion.yaml` 导出网页、公众号、视频三类成品。

**做任何片子之前，先读 [.claude/skills/motion-film/SKILL.md](.claude/skills/motion-film/SKILL.md)。** 流程、场景约定、成品规格和核对清单都在那里；`references/` 里是引擎 API、动效手法、风格和平台要点，`assets/` 里是场景骨架和设计文档模板。

- 一支片子 = `scenes/<名>.py`（代码）+ `scenes/<名>.md`（设计），可选 `assets/<名>/`（专用素材）、`web3d/<名>*.js`（3D 模块）。这些是具体内容，不入库。
- 讲什么、什么风格、什么镜头由目标决定；参考风格和已有的片子只是起点，不要照搬。
- 成品只用 `uv run motion render <名>` 导出（不写片名会把所有片子都重出一遍），草稿和中间文件都在 `out/temp/`。
- `motion/`（引擎）和 `motion.yaml`（输出规格）是所有片子共用的，只为通用能力改；改完用同一时刻的单帧确认已有的片子没变。
- 交付前看过画面：`uv run motion still --sheet <名>`、`uv run motion peek <文件> --edges`。
- 内容常来自前端项目 SpatialXomics（新闻在 `src/features/news/content/`），只读不改。
- 和用户用中文交流，项目文档也用中文。
