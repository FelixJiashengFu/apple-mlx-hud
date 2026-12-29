# 运行、测试与打包

## 已有桌面 ZIP

解压后直接打开 `MLX HUD.app`。包内含 CPython 3.12、MLX、MLX-LM 和本地服务，运行不需要安装 Node、Rust 或系统 Python。将 `mlx-hud` 与应用保留在同一目录即可直接使用命令行。模型不随 ZIP 分发。

可直接从设置里添加已有 MLX 模型。需要复现实验时，在解压目录按需运行以下下载命令。脚本匿名连接 Hugging Face，在 `~/.mlx-hud/models` 保存固定版本的公开模型，并校验大文件摘要。加 `--small-only` 只下载 0.6B。

```sh
"./MLX HUD.app/Contents/Resources/runtime/bin/python3.12" -s -B scripts/fetch_models.py
./mlx-hud doctor
```

## 从源码运行

适用环境为 Apple Silicon Mac、macOS 15 及以上、Python 3.12、[uv](https://docs.astral.sh/uv/) 和 Xcode Command Line Tools。已在 M2、macOS 27.3.1 上测试。用系统 WebKit 显示桌面窗口，浏览器版静态资源没有外部 CDN 依赖。

```sh
uv venv --python 3.12 --managed-python .venv
uv pip install --python .venv/bin/python -r requirements-macos.txt
./scripts/build_sensors.sh
.venv/bin/python -m mlx_hud doctor
.venv/bin/python -m mlx_hud serve --open
```

若缺模型，可手动执行 `.venv/bin/python scripts/fetch_models.py`，再到面板重新扫描。参考权重约 2.63 GB，下载至专用目录。想使用其他位置可执行 `.venv/bin/python -m mlx_hud serve --models "/path/to/models" --port 8472 --idle 300 --open`。`--models` 可重复，`--data` 可指定独立的测量目录。跳过可选采集器构建时，GPU 读数会留空，其他推理功能独立可用。

## 构建独立包

在全新的 uv 管理的 CPython 3.12 虚拟环境中操作，检查 `.venv` 没有额外包。构建脚本会复制该环境里的包及 Python 运行时，编译 Swift 窗口、图标和采集器，最后执行本地签名校验。已生成的旧版会保留在 `.work/previous-*.app`。

```sh
.venv/bin/python scripts/build_app.py
codesign --verify --deep --strict --verbose=2 "MLX HUD.app"
```

若构建机默认选择要求更新系统版本的 MLX wheel，可像本次桌面包一样，指定同版本的 macOS 15 arm64 构建。请为下列命令选择空的目标目录。

```sh
python3 -m pip install --no-deps --only-binary=:all: --platform macosx_15_0_arm64 \
  --python-version 3.12 --target .work/metal-15 --no-compile mlx==0.33.0 mlx-metal==0.33.0
.venv/bin/python scripts/build_app.py --metal .work/metal-15
```

## 验证

```sh
.venv/bin/python -B -m unittest discover -s tests -v
ruff check mlx_hud scripts tests
deno lint mlx_hud/web/*.js
deno test tests/timeline_test.js
```

真实推理与浏览器验收使用单独的数据目录。先启动测试服务，在另一个终端顺序执行后面几条。测试用 Python 环境需另装 Playwright 和 OpenAI 客户端，并具备本机 Chrome。若已有 axe-core，可为 `tests/ui.py` 加 `--axe /path/to/axe.min.js`。测试不会连接 OpenAI 云端。

```sh
.venv/bin/python -m mlx_hud serve --data .work/live --port 18471 --idle 20
```

先为独立测试库写入一组配对记录，供浏览器确认筛选与复测。后面的检查会提交实测请求。

```sh
.venv/bin/python -m mlx_hud bench --data .work/live --mode draft --model Qwen3-4B-4bit --draft Qwen3-0.6B-4bit --task correction --pairs 3
python3 tests/ui.py --port 18471 --generate
python3 tests/ui_reuse.py --port 18471 --model Qwen3-4B-4bit
python3 tests/api_reuse.py --port 18471
python3 tests/client_smoke.py --port 18471 --idle-check
.venv/bin/python scripts/build_replay.py
python3 tests/ui_replay.py
python3 tests/ui_glass.py
python3 tests/ui_history.py
```

参见 [1.1 性能实验](performance.md) 中的指标、基线、原始数据和复现命令。

## 第三方组件

本项目应用层代码使用 [MIT](../LICENSE) 许可。MLX HUD 与 Apple、MLX 项目及模型发布方无隶属关系。桌面包的 CPython 许可保留在 `runtime/lib/python3.12/LICENSE.txt`，各 Python 包的许可和元数据保留在各自的 `*.dist-info` 中。精确依赖见 `requirements-macos.txt`。

- [MLX](https://github.com/ml-explore/mlx) 和 [MLX-LM](https://github.com/ml-explore/mlx-lm) 负责张量计算与生成。
- [aiohttp](https://github.com/aio-libs/aiohttp) 提供回环 HTTP 与流式传输。[psutil](https://github.com/giampaolo/psutil) 提供整机资源采样。
- 可选模型为 [Qwen3-4B-4bit](https://huggingface.co/mlx-community/Qwen3-4B-4bit) 和 [Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit)。下载与使用遵循各模型卡和上游条款。
- [Ollama HUD](https://github.com/FelixJiashengFu/ollama-hud) 是本项目参考的同系列分析工具。MLX HUD 直接运行本地 MLX 权重，两者可独立使用。

## 制作发布包

独立回放 HTML 由同一套前端组件构建。打包时需要 Deno 的 `bundle` 子命令，本次使用 Deno 2.9.10。构建只使用仓库内模块，回放文件打开后无需安装 Deno 或 MLX。

使用独立目录组装应用时，在构建命令后加 `--output-dir .work/release`，并将生成的应用传给打包脚本。

```sh
.venv/bin/python scripts/readme_art.py
.venv/bin/python scripts/package_release.py --app ".work/release/MLX HUD.app"
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
```

打包会核对应用代码、签名和只读样例，检查是否夹带本机目录或模型权重。构建时只对复制出的 Python 库和配置做路径重定位。输出包括桌面包、离线 HTML、源码包、M2 数据包和校验清单。桌面包同时包含一份相同的离线 HTML。

## 参与改进

报告问题时，请提供芯片、系统版本、模型 ID、量化配置和最短复现步骤。分享导出前请检查模型名称和时间信息。提交新的性能结论时，附上成对测量、输出核验和适用任务范围。请勿上传个人提示词、密钥、模型权重或本机历史数据库。
