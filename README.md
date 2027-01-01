<h1 align="center">
  <img src="docs/readme/wordmark-zh.svg" width="100%" alt="MLX HUD · 在 Apple 芯片上分析本地模型推理">
</h1>

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a> · <a href="#开始使用">开始使用</a> · <a href="#apple-m2-实测">M2 实测</a> · <a href="#接入本地-api">API</a>
</p>

<p align="center"><a href="https://github.com/FelixJiashengFu/apple-mlx-hud#start-of-content" title="打开仓库后，点击右上角的 Star"><img src=".github/star-zh.svg" width="182" height="36" alt="在 GitHub 点星 · apple-mlx-hud"></a></p>

<p align="center">
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-macOS-arm64.zip"><img src="docs/readme/download-zh.svg" height="33" alt="下载 Apple 芯片 Mac 桌面版"></a>
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-Replay.html"><img src="docs/readme/try-zh.svg" height="33" alt="下载离线回放 HTML"></a>
</p>

<p align="center">
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.4.0"><strong>v1.4.0 发布说明</strong></a> · macOS 15+ · <a href="LICENSE">MIT</a> · <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/SHA256SUMS.txt">SHA-256</a>
</p>

**模型迟迟不开口，时间花在哪儿？** MLX HUD 把一条 [MLX-LM](https://github.com/ml-explore/mlx-lm) 请求拆成首 Token 等待和后续生成。你可以逐点查看出词间隔、KV 缓存和内存峰值，再用同一个问题跑两组设置，核对哪组更快、回答有没有变。

[![MLX HUD 1.3 在 Mac 上对齐两次真实请求。798 毫秒时，复用组已生成全部 22 个 Token，完整预填组尚未输出首个 Token。](docs/readme/first-run-zh.png)](docs/readme/first-run-zh.png)

*1.3 桌面版实机截图 · 左侧为 M2 配对回放，右侧为当前系统读数。第一对请求进行到 798 毫秒时，复用组已完成，完整预填组仍在等待首个 Token。*

**不装应用也能试。** 下载[独立回放文件](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-Replay.html)，用浏览器打开即可离线拖动时间轴。内含 7 组实验、24 对实测。用左右键逐个检查出词时刻，或打开自己的 HUD 配对 JSON（最多 32 MiB）。文件在本地解析，不上传，不写入测量历史。

## 1.4 新功能 · 找出慢在哪个 Token

[从源码构建](docs/build.md) · [更新说明](docs/releases/v1.4.0.md)

| 搜索全部请求，圈定耗时区间 | 定位到最长间隔，放大前后步骤 |
|:--|:--|
| [![请求记录按总耗时显示 48 条实测的分布与 P95](docs/readme/history-zh.png)](docs/readme/history-zh.png) | [![投机解码第 3 至 4 个 Token 间隔 135.33 毫秒](docs/readme/gap-zh.png)](docs/readme/gap-zh.png) |

1. 按 <kbd>/</kbd> 搜索全部本机历史，选「最长间隔」并从高到低排序。点一根柱子可筛出对应区间，导出 CSV 会包含全部匹配页。
2. 点行末的曲线图标，直接查看停顿。图中第 3 到第 4 个 Token 之间隔了 **135.33 ms**。用方向键逐步查看，或在三个最长间隔之间跳转。
3. 跨页勾选两条完整请求，点「对比」。按请求开始时间对齐可看总等待，按首个 Token 对齐可比较后续生成。独立请求可能有不同的输入和输出长度，判断配置效果请使用配对实验。

在 4,096 条记录的测试库中，历史首页的 JSON 从 176,194 降到 9,284 字节。长轨迹最后 60 次更新的浏览器脚本耗时中位数从 83.44 降到 27.44 毫秒。首次统计覆盖全库，查询和序列化多用约 1 毫秒。[测量条件与原始记录](docs/performance.md)

## 开始使用

1. **下载应用。** 解压 [Mac 桌面包](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-macOS-arm64.zip)，打开 `MLX HUD.app`。包内含 Python、MLX、MLX-LM 和命令行工具，模型权重另放。
2. **先看一组结果。** 没有模型时，点右上角设置按钮，打开「实测示例」。七组 M2 测量可直接查看，独立于你的本机历史。
3. **运行自己的模型。** 在设置里选择已发现的模型，或点「添加模型文件夹」。回到「实时监控」，点「运行推理」，选一个任务或输入自己的提示词，按 <kbd>⌘</kbd> + <kbd>Enter</kbd> 提交。
4. **比较两种设置。** 打开「对照实验 → 前缀复用实验」。主模型选 Qwen3 4B，先保留长文预设，运行三对。点任意一轮，查看两组首 Token 延迟、总耗时、能量估计与输出校验。

> [!NOTE]
> 桌面包面向 Apple 芯片 Mac，采用本地临时签名，尚未通过 Apple 公证。实测系统为 macOS 27.3.1。若系统提示无法验证应用，请先核对来源和校验值，参阅 [Apple 的安全打开说明](https://support.apple.com/zh-cn/102445)。

<details>
<summary><strong>选择现有模型，或下载实验用的两份权重</strong></summary>

选择包含 `config.json`、分词器和 `.safetensors` 权重的 MLX-LM 模型目录。默认会检查 `~/.mlx-hud/models`、Hugging Face 和 LM Studio 的本地缓存。

若要复现实验，在解压后的目录运行下面的命令。脚本会从 Hugging Face 下载固定版本的 [Qwen3 4B](https://huggingface.co/mlx-community/Qwen3-4B-4bit) 和 [Qwen3 0.6B](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit)，两者均为 4-bit，合计约 2.63 GB。只下载小模型可加 `--small-only`。

```sh
"./MLX HUD.app/Contents/Resources/runtime/bin/python3.12" -s -B scripts/fetch_models.py
./mlx-hud doctor
```

下载后在设置中点「重新扫描」。只验证普通推理需要一份模型。测试投机解码时，主模型和草稿模型的词表与结束标记必须一致。

</details>

<details>
<summary><strong>从源码启动</strong></summary>

在 Apple 芯片 Mac 上准备 Python 3.12、uv 和 Xcode Command Line Tools。

```sh
git clone https://github.com/FelixJiashengFu/apple-mlx-hud.git
cd apple-mlx-hud
uv venv --python 3.12 --managed-python .venv
uv pip install --python .venv/bin/python -r requirements-macos.txt
./scripts/build_sensors.sh
.venv/bin/python -m mlx_hud serve --open
```

可选采集器负责 GPU 占用与能耗。跳过构建时，对应读数留空。[开发、测试与打包说明](docs/build.md)

</details>

### 实际运行一次追问

[![MLX HUD 在 M2 上处理第二个问题。1,445 个输入 Token 中复用 1,427 个，重新处理 18 个，首 Token 用时 276 毫秒。](docs/readme/reuse-zh.png)](docs/readme/reuse-zh.png)

*桌面包实机截图 · 把问题从 S043 换成 S044，模型只需重新处理 18 个输入 Token。图中 276 ms 是[这一次请求](docs/benchmarks/readme-run.json)的读数。*

## Apple M2 实测

### 同一份长文，换一个问题

在 16 GiB 的 M2 上，Qwen3 4B 4-bit 读取一份 64 行的合成光谱仪记录。先问 S043，再换四个行号。每个新问题都先复用上文，然后用空缓存完整重算。八份回答全部匹配参考行。

[![四个问题的推理总耗时对照。复用约需 1.02 至 1.13 秒，完整预填约需 8.37 至 11.89 秒。配对加速比中位数为 8.22 倍。](docs/readme/latency-zh.svg)](docs/readme/latency-zh.svg)

| 4 对请求的中位数 | 完整预填 | 前缀复用 |
|:--|--:|--:|
| 需要处理的输入 Token | 1,445 | **19** |
| 首 Token 等待 | 7.592 s | **253 ms** |
| 推理总耗时 | 8.438 s | **1.051 s** |
| 整机 GPU 能量估计 | 91.22 J | **9.68 J** |

首次读取仍要处理完整材料。这组问题的答案都很短，共用开头也很长。**8.22×** 是每对总耗时相除后再取中位数。模型加载、分词和网络时间另计。[四对原始记录](docs/benchmarks/prefix-changed.json) · [测试方法](docs/performance.md)

### 哪种设置能省时间？

| 任务与变更 | 配对数 | 配对加速比 | 参考答案通过 |
|:--|--:|--:|--:|
| 完全重复同一问题，复用 1,444 个 Token | 4 | **10.445×** | 8 / 8 |
| 拼写纠错，开启草稿模型 | 3 | **1.172×** | 6 / 6 |
| JSON 编辑，开启草稿模型 | 5 | 0.989× | 10 / 10 |
| 长文检索，改用 8-bit KV | 3 | 0.857× | 6 / 6 |
| 0.6B 拼写纠错，改用 4-bit KV | 3 | 0.689× | 3 / 6 |

除末行外，主模型均为 Qwen3 4B 4-bit。各实验独立预热，正式轮次交替执行 AB、BA。大于 1× 表示变更后更快。前一节的换问题测试单独采用固定顺序。

**完全重复问题**时，首 Token 从 7.593 秒降到 52.5 毫秒，解码速度仍在 29 tok/s 左右。**JSON 编辑**采纳了 65/75 个草稿，但五轮中只赢两轮。额外等待首 Token 花掉了后续生成省下的时间。

| [前缀复用 · 4 对](docs/readme/prefix-zh.png) | [投机解码 · 5 对](docs/readme/draft-zh.png) |
|:--:|:--:|
| [![完全重复输入的配对时间与答案校验](docs/readme/prefix-zh.png)](docs/readme/prefix-zh.png) | [![JSON 编辑的草稿采纳率、首 Token 代价与净耗时](docs/readme/draft-zh.png)](docs/readme/draft-zh.png) |

[下载 M2 实测数据](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-M2-benchmarks.zip) · [逐请求 CSV](docs/benchmarks/m2.csv) · [完整重复输入](docs/benchmarks/prefix-repeated.json) · [其他六组实验](docs/benchmarks/README.md)

<details>
<summary><strong>1.2 导出对比 · 4,096 条记录</strong></summary>

| 导出核心 | 1.1 | 1.2 |
|:--|--:|--:|
| JSON 峰值 Python 分配 | 38.21 MB | **0.22 MB** |
| JSON 序列化时间 | 103.56 ms | **6.87 ms** |
| CSV 峰值 Python 分配 | 19.37 MB | **0.35 MB** |
| CSV 序列化时间 | 71.12 ms | 74.33 ms |

同一组实测记录重复填充到 4,096 条，预热后计时七次取中位数，另跑一次测量峰值。CSV 为兼容新旧字段会预先读取列名。这里测的是导出核心，不含 HTTP、写盘或模型生成。[原始数据](docs/benchmarks/export-overhead.json)

</details>

<details>
<summary><strong>面板本身的开销 · 1.0 与 1.1 对比</strong></summary>

| 相同负载回放 | 1.0 | 1.1 |
|:--|--:|--:|
| 4,096 步，1,024 次实时统计更新 | 188.66 ms | **3.62 ms** |
| Chrome 每轮 60 次更新的主线程累计耗时 | 583.48 ms | **305.90 ms** |
| 每轮布局次数 | 123 | **65** |
| 迷你窗口初始响应 | 29,553 B | **1,252 B** |
| 服务启动至首次状态读回 | 539 ms | 541 ms |

这里测量的是监控开销。启动时间基本相同。前缀复用的收益需单独在模型上测量。[原始回放数据](docs/benchmarks/monitor-overhead.json)

</details>

## 一边用模型，一边看轨迹

<img align="right" src="docs/mini.png" width="36%" alt="Mac 置顶窗口，显示实时速度、首 Token、峰值内存和 GPU 利用率">

- **置顶监控**　点顶部窗口图标。在编辑器中调用本地 API，也能看见正在生成的速度和内存。
- **逐步看停顿**　打开「只看解码」，用方向键检查 Token 间隔。下方时间条始终保留首 Token 等待。
- **定位变化**　在「请求记录」中勾选两条记录，比较耗时、内存与输出长度。支持 JSON 和 CSV 导出。

<br clear="right">

面板采用[液态玻璃](docs/glass.md)，收 Token 时不重绘，不占用你要测的 GPU。系统开启“降低透明度”时显示纯色，可在「设置 → 外观」里切换。

[原生窗口截图](docs/mac.png) · [解码轨迹](docs/decode-only.png) · [指标定义与内核](docs/measurements.md)

## 接入本地 API

打开「本地 API」复制实际 Base URL 和模型 ID。桌面版默认使用 `http://127.0.0.1:8471/v1`，端口冲突时会另选空闲端口。只有经此服务的外部请求会实时出现在面板中。

```sh
curl http://127.0.0.1:8471/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "Qwen3-4B-4bit",
    "messages": [
      {"role": "user", "content": "用一句话解释统一内存。"}
    ],
    "max_tokens": 96,
    "stream": true
  }'
```

<details>
<summary><strong>Python 客户端 · 对同一份材料连续提问</strong></summary>

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8471/v1", api_key="local-only")
document = "\n".join(f"S{i:03d} | batch {i * 71 % 997:03d}" for i in range(1, 65))

for sample in ("S043", "S044"):
    answer = client.chat.completions.create(
        model="Qwen3-4B-4bit",
        messages=[{"role": "user", "content": f"{document}\n只返回 {sample} 的完整一行。"}],
        max_tokens=48,
        temperature=0,
        extra_body={"mlx_hud": {"mode": "reuse", "cache_scope": "logbook-1"}},
    )
    print(answer.choices[0].message.content)
    print(answer.usage.prompt_tokens_details.cached_tokens)
```

每次发送完整内容。给独立对话分配不同的 `cache_scope`，该字段只标识缓存。`prompt_tokens` 统计全部输入，`cached_tokens` 单列复用量。流式请求设置 `stream_options={"include_usage": True}` 可获取用量。

</details>

<details>
<summary><strong>终端 · 复现实验并导出</strong></summary>

在解压目录运行。`mlx-hud` 会优先使用旁边的 `MLX HUD.app`。CLI 独立运行，刷新面板即可查看共用历史。

```sh
./mlx-hud doctor
./mlx-hud run --model Qwen3-4B-4bit --task explain --max-tokens 160
./mlx-hud bench --mode reuse --model Qwen3-4B-4bit --task lookup --max-tokens 40 --pairs 4
./mlx-hud bench --mode draft --model Qwen3-4B-4bit --draft Qwen3-0.6B-4bit --task correction --pairs 3
./mlx-hud bench --mode kv --model Qwen3-4B-4bit --kv-bits 8 --task lookup --pairs 3
./mlx-hud export > mlx-results.json
./mlx-hud export --format csv > mlx-results.csv
```

</details>

## 本地数据与使用范围

- 支持 `/v1/models`、`/v1/chat/completions`、`/v1/completions` 和文本流式输出。单次运行一个任务，忙时返回 HTTP 409。服务只监听回环地址，同机其他程序也能访问。无需真实密钥，请勿将端口公开。
- `~/.mlx-hud/` 保存模型目录设置和 SQLite 记录。历史与导出保留参数、计时和校验结果，不保存提示词或回答正文。导出前仍建议核对模型名称和时间信息。
- 前缀复用默认关闭。开启后仅在内存中保留一份最多 256 MiB 的前缀缓存。切换模型、模式或会话，结束实验、取消任务或卸载模型都会清空。默认空闲 5 分钟卸载。
- GPU 功耗与能量为整机估计，可能包含其他应用。无法读取的指标显示为 `—`。

[报告问题](https://github.com/FelixJiashengFu/apple-mlx-hud/issues) · [下载源码](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/apple-mlx-hud-1.4.0-source.zip) · [贡献与打包](docs/build.md) · [MIT 许可](LICENSE)

独立社区项目，与 Apple 无隶属关系。
