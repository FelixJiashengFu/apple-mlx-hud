# MLX HUD releases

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
