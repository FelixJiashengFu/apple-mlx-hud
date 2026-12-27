"""Offline profiling harness for the dashboard and trace counters (no model required)."""

import argparse
import json
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.root.resolve()))
    import asyncio

    from mlx_hud import __version__
    from mlx_hud.runtime import Runtime
    from mlx_hud.server import SERVICE, state

    sample = json.loads((args.root / "docs/benchmarks/m2.json").read_text())
    svc = Runtime()
    for i in range(500):
        row = sample["runs"][i % len(sample["runs"])]
        svc.store.record(dict(row, id=f"{i:016x}", created=1_765_000_000 + i))
    for i in range(100):
        study = sample["studies"][i % len(sample["studies"])]
        svc.store.study(dict(study, id=f"{i:016x}", created=1_765_000_000 + i))
    # Replay 4096 step times in fixed batches of four. No simulated model results reach a user database.
    gaps = [
        x - y
        for row in sample["runs"]
        if row["mode"] == "native"
        for x, y in zip(row["stamps"][1:], row["stamps"], strict=False)
    ]
    times = [430.0]
    for i in range(4095):
        times.append(round(times[-1] + gaps[i % len(gaps)], 4))
    packets = [
        {
            "stamps": times[i : i + 4],
            "sample": [i + 4, 1024, 128, 128, 2048],
            "accepted": None,
            "proposed": None,
            "single_burst": False,
            "prefill_tps": 100.0,
        }
        for i in range(0, 4096, 4)
    ]

    def replay():
        svc.active = {"key": "bench", "phase": "prefill", "row": {"stamps": [], "samples": []}}
        if hasattr(svc, "reset_timing"):
            svc.reset_timing()
        for point in packets:
            svc._sample(point)
        row = svc.active["row"]
        svc.active = None
        return {
            k: row[k]
            for k in (
                "tokens",
                "ttft_ms",
                "decode_tps",
                "gap_p95_ms",
                "gap_max_ms",
                "effective_tps",
            )
        }

    def measure(f, n=7):
        f()
        numbers = []
        for _ in range(n):
            us = perf_counter_ns()
            result = f()
            numbers.append(round((perf_counter_ns() - us) / 1e6, 4))
        return {"median_ms": round(statistics.median(numbers), 4), "ms": numbers}, result

    from types import SimpleNamespace

    request = SimpleNamespace(app={SERVICE: svc}, query={})
    loop = asyncio.new_event_loop()
    results = {"version": __version__, "runs": 500, "studies": 100}
    results["trace"], results["last"] = measure(replay, 5)
    for view in ("monitor", "mini", "lab", "history"):
        request.query = {"view": view}
        entry, raw = measure(lambda: loop.run_until_complete(state(request)).body, 11)
        entry["bytes"] = len(raw)
        results[view] = entry
    loop.close()
    svc.store.close()
    print(json.dumps(results, indent=2))
    if hasattr(svc.store, "table_rows"):
        assert results["last"]["tokens"] == 4096 and results["last"]["gap_p95_ms"] == 70.41
        assert results["mini"]["bytes"] < 10000 and results["monitor"]["bytes"] < 30000
    if args.output:
        args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
