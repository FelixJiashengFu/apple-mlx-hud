# MLX HUD · Apple M2 measurements

**2026-12-27** · Apple M2 · 16 GiB · macOS 27.3.1 · MLX 0.33.0 · MLX-LM 0.32.2

[中文测试方法](https://github.com/FelixJiashengFu/apple-mlx-hud/blob/v1.4.0/docs/performance.md) · [English methods](https://github.com/FelixJiashengFu/apple-mlx-hud/blob/v1.4.0/docs/guide.en.md)

The standalone ZIP keeps JSON and CSV files in `data/` and both SVG comparisons in `charts/`. In the repository, the data files are next to this document. The following groups are independent. Do not pool their timing baselines.

独立压缩包内的 `data/` 存放原始测量，`charts/` 存放中英文对照图。仓库中的数据文件和本文档同目录。不同组分别计时，不能跨组拼接基线。

| File | Contents | 内容 |
|---|---|---|
| `prefix-changed.json` | Four follow-up questions. Reuse first, then recompute. | 更换问题，按固定顺序比较复用与完整重算 |
| `prefix-repeated.json` | Four identical-input pairs in AB / BA order | 完全相同的输入，交替顺序 |
| `readme-run.json` | The two requests captured for the S043 → S044 screenshots | README 截图对应的独立两次运行 |
| `m2.json` and `m2.csv` | Six studies, 20 measured pairs. CSV holds one row per timed request. | 六组实验，共 20 对。CSV 逐请求列出 |
| `desktop-cli.json` | Three spelling-correction pairs from a separate desktop CLI run | 桌面包命令行独立纠错复测 |
| `export-overhead.json` | Seven warm export trials per version on a 4,096-row fixture | 4,096 条记录的导出核心对照 |
| `monitor-overhead.json` | Browser, startup and profiler replays, separate from inference | 界面、启动与统计开销，独立于模型推理 |
| `history-traces.json` | Dec 29 history and rendering fixtures, plus separate model checks | 12 月 29 日全库查询、绘图开销与独立模型功能检查 |

**Units.** Times are milliseconds except Unix timestamps, which are seconds. Memory is in bytes and GPU energy estimates are system-wide joules. `speedup` is A duration divided by B duration per pair. Aggregate by median of ratios. A ratio above one favors B. `check` indicates exact reference agreement. A null reference check means no reference was supplied.

**单位。** 除以秒记录的 Unix 时间戳外，耗时使用毫秒。内存以字节记录，整机 GPU 能量估计以焦耳记录。每对先用 A 耗时除以 B 耗时，再取比值中位数。大于 1 倍表示 B 更快。`check` 表示是否与参考答案逐字一致，空值表示没有参考答案。

The records exclude prompts, answer text and model weights. The presets and exact references are in [jobs.py](https://github.com/FelixJiashengFu/apple-mlx-hud/blob/v1.4.0/mlx_hud/jobs.py).
