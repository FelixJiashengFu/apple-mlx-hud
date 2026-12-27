"""Replay identical profile rows in a private SQLite fixture and measure export allocations."""

import argparse
import gc
import json
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--count", type=int, default=4096)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))
    from mlx_hud import __version__
    from mlx_hud.storage import Store, as_csv, encode, slim

    data = json.loads((root / "docs/benchmarks/m2.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        store = Store(folder)
        fixture = []
        for i in range(args.count):
            row = dict(data["runs"][i % len(data["runs"])], created=1765000000 + i, id=f"{i:016x}")
            fixture.append(
                (row["id"], row["created"], row["study_id"], encode(slim(row)), encode(row))
            )
        with store.db:
            store.db.executemany("INSERT INTO runs VALUES(?,?,?,?,?)", fixture)
        for item in data["studies"]:
            store.study(item)
        del fixture

        def run(fmt):
            if hasattr(store, "chunks"):
                yield from store.chunks(fmt)
            else:
                body = (
                    encode(store.export()) if fmt == "json" else "\ufeff" + as_csv(store.rows(-1))
                )
                yield body.encode()

        def measure(fmt, mem=False):
            gc.collect()
            if mem:
                tracemalloc.start()
            start = time.perf_counter()
            n = 0
            for part in run(fmt):
                n += len(part)
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            peak = tracemalloc.get_traced_memory()[1] if mem else None
            if mem:
                tracemalloc.stop()
            return n, elapsed, peak

        report = {"version": __version__, "rows": args.count, "repetitions": args.repeat}
        for fmt in ("json", "csv"):
            measure(fmt)
            times = [measure(fmt)[1] for _ in range(args.repeat)]
            size, _, peak = measure(fmt, True)
            report[fmt] = {
                "bytes": size,
                "peak_bytes": peak,
                "ms": times,
                "median_ms": statistics.median(times),
            }
            print(fmt, report[fmt], flush=True)
        store.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
