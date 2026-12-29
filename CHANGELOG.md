# MLX HUD releases

## [1.4.0](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.4.0) · 2026-12-29

- Search the entire request history, select an interval in one of five metric distributions and export every match as CSV. The same filters are available in the CLI.
- Pin two requests across pages and replay them side by side. Align at request start or first token. Inspect the three longest inter-token gaps with up to twelve neighboring steps per side.
- Append new chart coordinates as tokens arrive, keep expanded plots live and reuse the panel during prefill. On an M2, median browser scripting time for the last 60 updates of a 4,096-step trace fell from 83.44 to 27.44 ms. [Measurements](docs/benchmarks/history-traces.json)
- Include the offline viewer in the Mac ZIP. Previously stored runs and the existing JSON and CSV export formats remain compatible.

新增全量历史检索、区间筛选、跨页对比、首 Token 对齐和长停顿定位。实时展开图跟随生成更新，长轨迹采用增量绘制。详见[更新说明](docs/releases/v1.4.0.md)。

## [1.3.0](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.3.0) · 2026-12-27

- Redraw the dashboard, offline viewer and Mac window in [liquid glass](docs/glass.md). Panels refract the backdrop in WebGL2, in Chrome and in the Mac app. The canvas is not redrawn while tokens arrive.
- Follow the system's Reduce transparency and Increase contrast settings, or choose the panel material in Settings.
- Import MLX while the run form is open. With the form open for two seconds, the median from submit to first text on a fresh worker fell from 2,066 ms to 909 ms (Qwen3 0.6B, M2, three runs each).
- Keep saving results while an export reads the history. During a CSV export of 4,096 rows, saving one result took a median of 81 ms before and 0.2 ms now. The database uses write-ahead logging.
- Let the browser revalidate interface files. A reload transfers 6 KB instead of 172 KB. The first load takes about 11 ms longer because it compiles the glass shader.
- Keep the resource monitor and idle release running after a failed sensor reading.

仪表盘、离线回放和桌面窗口改用[液态玻璃](docs/glass.md)，可在设置里切换面板材质。填写运行表单时提前导入 MLX，首次推理更快出字。导出历史时不再阻塞结果写入。详见[发布说明](docs/releases/v1.3.0.md)。

## [1.2.0](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.2.0) · 2026-12-27

- Replay 24 pairs from seven measured Apple M2 experiments with a common time axis. Step by token, jump to either first token and compare completion times.
- Explore before installing any weights. Open a paired JSON file in the dashboard or the portable offline HTML viewer. Imported data stays local to the page.
- Export JSON and CSV incrementally. The desktop and web service release their database snapshot before sending bytes to the client. The command line now supports `export --format csv`.
- On a 4,096-row fixture, peak traced Python allocations fell from 38.21 MB to 0.22 MB for JSON and from 19.37 MB to 0.35 MB for CSV. CSV serialization took 3.21 ms longer at the median. [Raw data](docs/benchmarks/export-overhead.json)

新增跨平台离线回放、首次使用的实测示例、逐 Token 对照与本地 JSON 导入。大历史导出改用分批写入，保留旧版字段。详见[发布说明](docs/releases/v1.2.0.md)。

## [1.1.0](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.1.0) · 2026-12-27

First GitHub release for Apple silicon. [English guide](docs/guide.en.md) · [中文使用说明](README.md)

### Inference

- Opt in to a single in-memory prefix slot for follow-up questions. Check the reused and newly processed token counts in the dashboard or the OpenAI-style usage fields.
- Compare a fresh pass and a reuse hit on the same input. Prefix lookup and bookkeeping are timed separately.
- Retain per-request draft verification, KV precision and prefill comparisons, exact reference checks and batch break-even estimates.

### Dashboard

- Inspect the decode segment on its own time axis. Keep the full first-token wait visible below the plot.
- Read streaming output in the lower pane and edit the previous reuse request without leaving the dashboard.
- Update gap statistics incrementally and reuse existing SVG elements. Load experiment details on demand.

### Distribution

- Bundle the MLX-LM runtime, ad hoc signed Mac app and CLI. Model weights remain separate.
- Resolve the packaged Python library and configuration relative to the installed runtime.
- Ship [bilingual screenshots and measurements](docs/performance.md), the source archive, raw M2 data and SHA-256 checksums.

### 中文摘要

新增同一会话内的前缀复用、完整预填对照、仅查看解码阶段和底部流式回答。逐步统计改为增量更新，图表保留已有节点。桌面包内置运行环境，权重另行选择或下载。发布附件包含源码、独立 M2 数据包和校验清单。
