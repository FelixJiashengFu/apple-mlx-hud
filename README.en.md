<h1 align="center">
  <img src="docs/readme/wordmark-en.svg" width="100%" alt="MLX HUD · Profile local inference on Apple silicon">
</h1>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong> · <a href="#quick-start">Quick&nbsp;start</a> · <a href="#apple-m2-results">M2&nbsp;results</a> · <a href="#local-api">API</a>
</p>

<p align="center"><a href="https://github.com/FelixJiashengFu/apple-mlx-hud#start-of-content" title="Open the repository and select Star at the top right"><img src=".github/star.svg" width="192" height="36" alt="Star on GitHub · apple-mlx-hud"></a></p>

<p align="center">
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-macOS-arm64.zip"><img src="docs/readme/download-en.svg" height="33" alt="Download the Apple silicon Mac app"></a>
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-Replay.html"><img src="docs/readme/try-en.svg" height="33" alt="Download the offline HTML replay"></a>
</p>

<p align="center">
  <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.4.0"><strong>Release v1.4.0</strong></a> · macOS 15+ · <a href="LICENSE">MIT</a> · <a href="https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/SHA256SUMS.txt">SHA-256</a>
</p>

**Where did the wait go?** MLX HUD separates time to first token from the rest of an [MLX-LM](https://github.com/ml-explore/mlx-lm) request. Inspect gaps between tokens, KV allocation and peak memory. Then compare two configurations on the same input and check whether the answers changed.

[![MLX HUD 1.3 on macOS. At 798 ms the reuse run has produced all 22 tokens while the fresh run is waiting for its first.](docs/readme/first-run-en.png)](docs/readme/first-run-en.png)

*Captured on a Mac. The left panel replays a measured M2 pair. The right panel shows live system readings. At 798 ms, the reuse run has finished and the full pass is still waiting for its first token.*

**Try it without installing the app.** Download the [standalone replay](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-Replay.html) and open it in a browser. Scrub 24 measured pairs across seven experiments, step through token arrivals with the arrow keys or open your own paired HUD JSON (up to 32 MiB). The viewer works offline and keeps imported files out of your measurement history.

## Finding a slow token in 1.4

[Build instructions](docs/guide.en.md) · [Change notes](docs/releases/v1.4.0.md)

| Search the full history and select a duration range | Inspect the longest gaps in context |
|:--|:--|
| [![Distribution of 48 measured requests, including the median and P95](docs/readme/history-en.png)](docs/readme/history-en.png) | [![The 135.33 ms gap between tokens 3 and 4 during speculative decoding](docs/readme/gap-en.png)](docs/readme/gap-en.png) |

1. Press <kbd>/</kbd> to search all local requests. Choose **Longest gap** and sort highest first. Select a histogram bar to narrow the list. Filtered CSV includes every matching page.
2. Click the chart icon at the end of a row. In this example, the pause between tokens 3 and 4 lasted **135.33 ms**. Step through the trace with the arrow keys or jump between the three longest gaps.
3. Select two completed requests across pages and click **Compare**. Align at request start to include the initial wait, or at first token to isolate generation. Independent requests can have different input and output lengths. Use paired experiments to evaluate a configuration.

With 4,096 rows, the first history page went from 176,194 to 9,284 JSON bytes. During the last 60 updates of a long trace, median browser script time fell from 83.44 to 27.44 ms. Computing a full-history distribution adds about 1 ms to the initial query and serialization. [Methods and raw data](docs/performance.md)

## Quick start

1. **Get the app.** Extract the [Mac archive](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-macOS-arm64.zip), open `MLX HUD.app` and click **EN**. The download includes Python, MLX, MLX-LM and a command line tool. Model weights are separate.
2. **Explore without weights.** Open **Settings → Sample data** for seven recorded M2 experiments. These read-only examples stay separate from local history.
3. **Run a model.** Choose a detected model in Settings or use **Add model folder**. In **Monitor → Run inference**, select a preset or type a prompt. Press <kbd>⌘</kbd> + <kbd>Enter</kbd> to submit.
4. **Compare two settings.** Open **Experiments → Test reuse**. Choose Qwen3 4B, keep the long-context preset and start with three pairs. Select a pair to inspect latency, duration, energy estimates and reference checks.

> [!NOTE]
> The desktop build targets Apple silicon Macs. It has an ad hoc signature and is not notarized by Apple. Testing used macOS 27.3.1. If macOS cannot verify the app, check its source and checksum and review [Apple’s guidance on opening apps safely](https://support.apple.com/en-us/102445).

<details>
<summary><strong>Choose local weights or fetch the reference models</strong></summary>

Select an MLX-LM directory with `config.json`, tokenizer files and `.safetensors` weights. The app checks `~/.mlx-hud/models`, Hugging Face and LM Studio caches.

To reproduce the examples, run these commands from the extracted folder. The script fetches pinned 4-bit versions of [Qwen3 4B](https://huggingface.co/mlx-community/Qwen3-4B-4bit) and [Qwen3 0.6B](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) from Hugging Face, about 2.63 GB in total. Add `--small-only` for the smaller model.

```sh
"./MLX HUD.app/Contents/Resources/runtime/bin/python3.12" -s -B scripts/fetch_models.py
./mlx-hud doctor
```

Click **Rescan** in Settings. Normal generation needs one model. Speculative decoding needs a draft model with matching vocabulary and end tokens.

</details>

<details>
<summary><strong>Run from source</strong></summary>

Use an Apple silicon Mac with uv, Python 3.12 and Xcode Command Line Tools.

```sh
git clone https://github.com/FelixJiashengFu/apple-mlx-hud.git
cd apple-mlx-hud
uv venv --python 3.12 --managed-python .venv
uv pip install --python .venv/bin/python -r requirements-macos.txt
./scripts/build_sensors.sh
.venv/bin/python -m mlx_hud serve --open
```

You can skip the optional sensor build. GPU utilization and energy readings will then appear as dashes. See the [developer guide](docs/guide.en.md) for testing and packaging.

</details>

### A live follow-up request

[![MLX HUD running on an M2. A follow-up question reused 1,427 of 1,445 input tokens and returned its first token in 276 ms.](docs/readme/reuse-en.png)](docs/readme/reuse-en.png)

*Captured from the desktop package on a Mac. Changing the question from S043 to S044 left only 18 input tokens to process. The 276 ms reading belongs to [this individual request](docs/benchmarks/readme-run.json).*

## Apple M2 results

### Same document, different questions

Qwen3 4B at 4-bit precision read 64 rows of synthetic instrument data on a 16 GiB Apple M2. One request for S043 primed the cache. For each of four new questions, the model first reused the previous prefix, then repeated the question with an empty cache. All eight answers matched the reference rows exactly.

[![Four paired inference times. Reuse took 1.02 to 1.13 seconds. Full prefill took 8.37 to 11.89 seconds. The median paired speedup was 8.22 times.](docs/readme/latency-en.svg)](docs/readme/latency-en.svg)

| Median across four pairs | Full prefill | Prefix reuse |
|:--|--:|--:|
| Input tokens processed | 1,445 | **19** |
| Time to first token | 7.592 s | **253 ms** |
| Total inference time | 8.438 s | **1.051 s** |
| System GPU energy estimate | 91.22 J | **9.68 J** |

The first request still pays for the full input. These questions share a long prefix and have short answers. **8.22×** is the median of the four paired duration ratios. Model loading, tokenization and network time are separate. [Raw pairs](docs/benchmarks/prefix-changed.json) · [Measurement notes](docs/guide.en.md#reading-the-numbers)

### Which changes paid off?

| Workload and change | Pairs | Paired speedup | Reference checks passed |
|:--|--:|--:|--:|
| Identical question, reuse 1,444 tokens | 4 | **10.445×** | 8 / 8 |
| Spelling correction, enable drafting | 3 | **1.172×** | 6 / 6 |
| JSON edit, enable drafting | 5 | 0.989× | 10 / 10 |
| Long-context lookup, 8-bit KV | 3 | 0.857× | 6 / 6 |
| Spelling correction on 0.6B, 4-bit KV | 3 | 0.689× | 3 / 6 |

The target was Qwen3 4B 4-bit except in the last row. Each side had a warmup. Timed trials in this table alternate AB and BA. Above 1× favors the change. The different-question test above used a fixed order.

For the **identical question**, time to first token fell from 7.593 s to 52.5 ms while decoding held near 29 tok/s. The **JSON edit** accepted 65 of 75 proposals, yet drafting won only two of five pairs. Extra wait for the first token outweighed the time saved during generation.

| [Prefix reuse · 4 pairs](docs/readme/prefix-en.png) | [Speculative decoding · 5 pairs](docs/readme/draft-en.png) |
|:--:|:--:|
| [![Timing and exact-match checks on identical input](docs/readme/prefix-en.png)](docs/readme/prefix-en.png) | [![Draft acceptance, first-token cost and net time on JSON edits](docs/readme/draft-en.png)](docs/readme/draft-en.png) |

[Download the M2 dataset](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/MLX-HUD-1.4.0-M2-benchmarks.zip) · [Per-request CSV](docs/benchmarks/m2.csv) · [Repeated input](docs/benchmarks/prefix-repeated.json) · [Six more experiments](docs/benchmarks/m2.json)

<details>
<summary><strong>Export comparison · 4,096 records</strong></summary>

| Export core | 1.1 | 1.2 |
|:--|--:|--:|
| Peak Python allocations for JSON | 38.21 MB | **0.22 MB** |
| JSON serialization time | 103.56 ms | **6.87 ms** |
| Peak Python allocations for CSV | 19.37 MB | **0.35 MB** |
| CSV serialization time | 71.12 ms | 74.33 ms |

A temporary test ledger repeats measured rows to reach 4,096 requests. Times are medians of seven warm runs. A separate pass measures peak allocations. CSV scans column names to preserve mixed-version fields. This measures serialization only, excluding HTTP, writing the output to disk and model generation. [Raw measurements](docs/benchmarks/export-overhead.json)

</details>

<details>
<summary><strong>Dashboard overhead · 1.0 versus 1.1</strong></summary>

| Same replay workload | 1.0 | 1.1 |
|:--|--:|--:|
| Live statistics, 1,024 updates across 4,096 steps | 188.66 ms | **3.62 ms** |
| Chrome main-thread work across 60 updates | 583.48 ms | **305.90 ms** |
| Layouts per replay | 123 | **65** |
| Initial compact-view response | 29,553 B | **1,252 B** |
| Service start to first state response | 539 ms | 541 ms |

These measurements cover the profiler itself. Startup time was essentially unchanged. Model inference is measured separately. [Raw replay measurements](docs/benchmarks/monitor-overhead.json)

</details>

## Keep the trace in sight

<img align="right" src="docs/readme/compact-en.png" width="36%" alt="Compact mode with decode speed, first token, peak memory, GPU and system memory">

- **Keep it on top.** Click the window icon in the desktop app to follow requests while working in an editor.
- **Inspect pauses.** Use **Decode only** and press the arrow keys to examine individual gaps. The time bar keeps the full first-token wait in view.
- **Track changes.** Pick two requests in **Requests** to compare duration, memory and output length. Export JSON or CSV.

<br clear="right">

Panels are drawn in [liquid glass](docs/glass.md) and are not redrawn while tokens arrive, so they stay out of the GPU time you measure. They turn solid when macOS reduces transparency. Change this in **Settings → Appearance**.

[Full monitor](docs/monitor-en.png) · [Native Mac window](docs/mac.png) · [How measurements work](docs/guide.en.md#reading-the-numbers)

## Local API

Open **Local API** to copy the active base URL and model ID. The desktop app defaults to `http://127.0.0.1:8471/v1` and chooses a free port if necessary. Only external requests routed through this service appear live.

```sh
curl http://127.0.0.1:8471/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "Qwen3-4B-4bit",
    "messages": [
      {"role": "user", "content": "Explain unified memory in one sentence."}
    ],
    "max_tokens": 96,
    "stream": true
  }'
```

<details>
<summary><strong>Python client · Ask two questions about the same material</strong></summary>

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8471/v1", api_key="local-only")
document = "\n".join(f"S{i:03d} | batch {i * 71 % 997:03d}" for i in range(1, 65))

for sample in ("S043", "S044"):
    answer = client.chat.completions.create(
        model="Qwen3-4B-4bit",
        messages=[{"role": "user", "content": f"{document}\nReturn only the entire row for {sample}."}],
        max_tokens=48,
        temperature=0,
        extra_body={"mlx_hud": {"mode": "reuse", "cache_scope": "logbook-1"}},
    )
    print(answer.choices[0].message.content)
    print(answer.usage.prompt_tokens_details.cached_tokens)
```

Send the complete input each time. Use a different `cache_scope` for each conversation. This field only identifies the cache. `prompt_tokens` counts the full input and `cached_tokens` counts the reused portion. For streaming usage, add `stream_options={"include_usage": True}`.

</details>

<details>
<summary><strong>CLI · Reproduce the comparisons and export results</strong></summary>

Run these commands from the extracted folder. Keep `mlx-hud` beside `MLX HUD.app` so it can use the bundled runtime. CLI runs use a separate process. Refresh the dashboard to see their saved results.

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

## Local data and limits

- The service supports `/v1/models`, `/v1/chat/completions`, `/v1/completions` and text streaming. It runs one job at a time and returns HTTP 409 when busy. It listens on loopback without requiring a secret. Other programs on your Mac can access it. Keep it off public networks.
- `~/.mlx-hud/` holds model locations and SQLite history. Saved records and exports include configuration, timing and verification results. They exclude prompts and replies. Check model names and timestamps before sharing exports.
- Prefix reuse is off by default. When enabled, the worker holds one prefix in memory, capped at 256 MiB. Switching models, modes or scopes, finishing an experiment, cancelling or unloading clears it. Idle weights unload after five minutes by default.
- GPU power and energy estimates cover the whole system and can include other apps. Unavailable measurements appear as a dash.

[Report an issue](https://github.com/FelixJiashengFu/apple-mlx-hud/issues) · [Source archive](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.4.0/apple-mlx-hud-1.4.0-source.zip) · [Contributing and builds](docs/guide.en.md) · [MIT license](LICENSE)

An independent community project, unaffiliated with Apple.
