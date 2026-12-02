#!/usr/bin/env bash
# 把框架放进当前目录，模拟一份刚克隆的仓库：引擎、输出规格、品牌素材，没有任何具体片子、成品和 skill。
# 再用 uv 装一份独立的依赖（走本机缓存），不碰原仓库的 .venv。
set -eu
REPO="${MOTION_REPO:-$(cd "$(dirname "$0")/../../../../.." && pwd)}"
for p in motion motion.yaml pyproject.toml uv.lock .python-version README.md .gitignore \
         web3d/index.html web3d/vendor assets/fonts assets/logo.svg assets/logo-dark.svg; do
  mkdir -p "$(dirname "$p")"
  cp -R "$REPO/$p" "$p"
done
mkdir -p scenes
uv sync --frozen --quiet
