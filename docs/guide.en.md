# MLX HUD developer guide

[English README](../README.en.md) · [中文构建说明](build.md) · [测量口径](measurements.md) · [Release v1.3.0](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/tag/v1.3.0)

## Search and compare requests in 1.4

Press `/` to search by model, task, mode or request ID. Pick a metric to inspect the median, nearest-rank P95 and maximum over completed requests with a valid reading. The graph counts one reading per request. For **Longest gap**, each reading is the maximum adjacent-token interval in one request. Mismatches and clipped results can have valid timing data. Cancelled requests are excluded from the graph.

The chart uses 20 equal-width intervals, or a single bar for constant values. Select a bar to filter the table. The final bar includes its upper boundary. All other upper boundaries are exclusive. Use **Export → Current filters** to save every matching page to CSV. Full JSON exports retain the original timestamps and experiment links.

Each row's chart opens a larger trace. Jump to a long gap to inspect up to twelve steps on each side, then use Home, End or the arrow keys. Select two requests on any pages to replay them together. Independent runs do not establish a speedup. In an experiment, select a pair to see its reference checks and time ratio. Switching alignment to **First token** leaves the full-duration ratio unchanged.

The `history` command and `GET /api/history` share filters. The examples below find the largest first-token waits, select requests between 100 and 500 ms inclusive and export mismatches. JSON pages start at zero and contain at most 15 summaries. The distribution describes the search before interval selection. `--since` takes Unix seconds.

```sh
./mlx-hud history --metric ttft_ms --sort high
./mlx-hud history --search correction --metric duration_ms --lo 100 --hi 500 --inclusive
./mlx-hud history --filter fail --csv > mismatches.csv
```

The first launch creates a SQLite expression index over existing summaries. Newly appended rows invalidate the cached distribution. This leaves request bodies and study metadata unchanged. [Performance data](benchmarks/history-traces.json)

## Replay a pair locally

Open **Settings → Sample data** in the Mac app, or download the [portable HTML replay](https://github.com/FelixJiashengFu/apple-mlx-hud/releases/download/v1.3.0/MLX-HUD-1.3.0-Replay.html). Each lane starts at zero. Hatching marks the first-token wait. The cursor starts when the faster side finishes. The time ratio at the top describes the selected pair. The summary below covers the whole study. The viewer reads matched JSON exports with both complete runs, including their original timestamps. A single unpaired request and CSV files lack the necessary pair metadata.

Run `./mlx-hud export --study STUDY_ID > pair.json` to limit an export to one experiment. The CLI also accepts `--format csv`. Large HTTP downloads use a temporary snapshot so slow clients never hold a read transaction. JSON is read incrementally, and the CSV writer looks for fields across all included versions. [Export benchmark](benchmarks/export-overhead.json).

## Reading the numbers

The reference machine was an Apple M2 with 16 GiB of unified memory running macOS 27.3.1. Tests used MLX 0.33.0 and MLX-LM 0.32.2. The four follow-up questions ran against Qwen3 4B 4-bit. The smaller Qwen3 0.6B 4-bit was also used as a draft model and in separate small-model checks.

| Measurement | What it covers |
|---|---|
| Time to first token, or TTFT | Time from starting generation until MLX-LM emits its first step. The first visible text can arrive later. |
| Inference duration | Generation through final synchronization. Process launch, loading, input formatting, tokenization and network time are separate. |
| Decode rate | Steps after the first divided by the time between the first and last steps. One burst has no sustained rate. A reported EOS counts as a step. |
| Gap P95 | Nearest-rank 95th percentile of adjacent step intervals. One verification pass can emit several accepted tokens at once. |
| KV allocation | Allocated blocks across layers, including unused capacity and draft KV where applicable. This is part of MLX active memory. |
| MLX peak | Peak active allocation, reset before each measured request. Process RSS, the reusable buffer pool and system memory describe different quantities. |
| GPU energy | Estimated energy over the inference interval from system-wide GPU counters. Other applications can contribute. Missing or invalid readings stay empty. |
| Reference check | Exact character match, including whitespace. Agreement across two answers alone says nothing about correctness. |

**Decode only** moves the graph origin to the first step. The complete time bar and raw timestamps stay unchanged. The rate plot uses a trailing 135 ms window when enough samples exist. The live and final P95 calculations are tested against each other at 1,024 intermediate states.

### Two ways to test a prefix

**Change the question.** Prime a synthetic 64-row log with S043. Ask for S044, S017, S056 and S032. For each new row, try the shared prefix first, then recompute the same question in a new scope. The fresh pass primes the next question. Each request uses 1,445 input tokens and permits 48 output tokens. All eight replies matched the correct line. The last fresh pass was unusually slow and remains in the [raw results](benchmarks/prefix-changed.json). This is a fixed-order test, separate from the alternating paired benchmark.

**Repeat the prompt.** Run the identical lookup with a 40-token output limit. Warm each configuration once, then time AB, BA, AB and BA. A starts with an empty cache. B reuses 1,444 input tokens and evaluates the final token again. The [four pairs](benchmarks/prefix-repeated.json) had median TTFTs of 7,592.649 and 52.455 ms. Median decode rates were 29.086 and 28.938 tok/s. The gain came from less input processing. For both tests, compute A/B for each pair before taking the median.

The [two README screenshots](benchmarks/readme-run.json) show one independent S043 → S044 interaction. Their 276 ms first-token reading is a single measurement. The shorter Python example in the README uses a different input.

### Trade-offs worth checking

- **Speculative decoding.** The meter observes proposal sampling and target verification shapes in the pinned MLX-LM version. It suppresses the denominator when the shapes are inconsistent. The [JSON edit trials](benchmarks/m2.json) accepted 65 out of 75 tokens but won only two of five pairs. Both models remain resident while timing each side.
- **KV precision.** On 0.6B, 4-bit KV cut the measured allocation from 28 MiB to 7.875 MiB. All three quantized spelling corrections missed the reference. Separately, the 0.6B model returned only the row ID for S043 and S044 with both fresh and reused inputs.
- **Batch planning.** Estimated net time saved equals batch size times median paired time saved, less the observed draft load and one B warmup. This assumes A is already warm. It excludes queueing. Rerun if prompt length or workload changes.
- **Dashboard overhead.** The [replay data](benchmarks/monitor-overhead.json) measure local processing and Chrome rendering. Six replays per version reduced median cumulative main-thread time from 583.48 ms to 305.90 ms across 60 updates. Service startup was essentially unchanged.

## Models, cache and privacy

Select a local MLX-LM directory, or start the server with `--models /path/to/models`. Repeat the option for additional roots. `--data` selects a separate measurement directory. `--idle 300` releases the worker after five idle minutes. `--idle 0` keeps it loaded.

The optional [prefix slot](../mlx_hud/prefix.py) requires ordinary MLX-LM KVCache layers, matching offsets and at least 16 shared initial tokens. It retains one entry up to 256 MiB in memory. Identical prompts still recompute the final input token. The slot does not return stored answers. Discarding a reference is not secure memory erasure. For sensitive inputs, use the default mode. Scope names are not authentication.

Each request starts with fresh KV unless explicitly testing or using prefix reuse. A request that cannot retain a suitable prefix can still complete. A paired reuse benchmark requires actual reuse and reports an error if the cache is unsuitable.

## Build and verify

The standalone [replay screenshot](readme/replay-en.png) shows the faster run at completion. Building the portable file requires Deno with the `bundle` subcommand (tested with 2.9.10). Running it needs only a browser.

Run the [source quick start](../README.en.md#quick-start) with uv-managed CPython 3.12. Use a fresh project virtual environment because the app builder copies its installed packages.

```sh
.venv/bin/python -B -m unittest discover -s tests -v
ruff check mlx_hud scripts tests
deno lint mlx_hud/web/*.js
.venv/bin/python scripts/build_app.py
codesign --verify --deep --strict --verbose=2 "MLX HUD.app"
.venv/bin/python scripts/package_release.py
```

For a macOS 15 target on a newer build host, put matching MLX and MLX Metal wheels into a clean directory. The build records the minimum OS required by the selected MLX library.

```sh
python3 -m pip install --no-deps --only-binary=:all: --platform macosx_15_0_arm64 \
  --python-version 3.12 --target .work/metal-15 --no-compile mlx==0.33.0 mlx-metal==0.33.0
.venv/bin/python scripts/build_app.py --metal .work/metal-15 --output-dir .work/release
.venv/bin/python scripts/package_release.py --app ".work/release/MLX HUD.app"
```

The build rewrites the copied Python library ID and resolves interpreter configuration relative to the runtime. It leaves the host interpreter untouched. The package script checks for build paths, verifies the code signature and emits a checksum manifest in `dist/`.

### Reproduce the performance tests

```sh
.venv/bin/python scripts/bench_reuse.py --output changed.json
.venv/bin/python scripts/bench_runtime.py --output runtime.json
python3 scripts/bench_browser.py --output browser.json
python3 scripts/bench_browser.py --long --output long-trace.json
.venv/bin/python scripts/bench_history.py --output history.json
deno test tests/timeline_test.js
python3 tests/ui_history.py
.venv/bin/python scripts/bench_export.py --repeat 7 --output export.json
./mlx-hud bench --mode reuse --model Qwen3-4B-4bit --task lookup --max-tokens 40 --pairs 4
```

The browser replay requires an environment with Chrome, Playwright, aiohttp and psutil. Real UI and OpenAI-client integration tests are in [tests](../tests). Use a separate data directory and port for those tests. The optional GPU sampler uses IOReport, an undocumented macOS interface whose availability can change.

## Contributing

For an inference issue, include macOS, chip, model ID, quantization, settings and the shortest reproducer you can share. Check exports for identifying model names or timestamps. Keep user prompts and private weights out of reports. For a performance change, include the raw pairs, a correctness check and the workload where it helps. Rebuild the README figures with `.venv/bin/python scripts/readme_art.py` when the evidence changes.

The application is [MIT licensed](../LICENSE). The packaged runtime retains CPython and third-party package notices. Each optional model is distributed under its own terms.
