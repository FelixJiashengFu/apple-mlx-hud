"""Profile history retrieval, not inference. Only writes to a temporary ledger."""

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter


def measure(fn, n=11):
    fn()
    elapsed = []
    for _ in range(n):
        start = perf_counter()
        result = fn()
        elapsed.append(round((perf_counter() - start) * 1000, 3))
    return {"median_ms": statistics.median(elapsed), "bytes": len(result), "ms": elapsed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=4096)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from mlx_hud.history import HistoryQuery
    from mlx_hud.runtime import Runtime
    from mlx_hud.server import view_state
    from mlx_hud.storage import encode, slim

    src = json.loads((root / "docs/benchmarks/m2.json").read_text())["runs"]
    with tempfile.TemporaryDirectory() as folder:
        service = Runtime(folder)
        # Same fixed payload on machines with different model catalogs.
        service.models = {}
        store = service.store
        with store.db:
            for i in range(args.rows):
                row = dict(src[i % len(src)], id=f"{i:016x}", created=1_765_000_000 + i)
                store.db.execute(
                    "INSERT INTO runs VALUES(?,?,?,?,?)",
                    (row["id"], row["created"], row["study_id"], encode(slim(row)), encode(row)),
                )

        def read(**params):
            return encode(store.history(HistoryQuery.parse(params))).encode()

        def state(view):
            return encode(view_state(service, view)).encode()

        def first(**params):
            store._overview = None
            return state("ledger") + read(**params)

        results = {
            "rows": args.rows,
            "legacy_500": measure(lambda: state("history")),
            "ledger_and_first_page": measure(first),
            "next_page": measure(lambda: read(page="1")),
            "slow_first_tokens": measure(lambda: first(sort="high", metric="ttft_ms")),
            "old_id": measure(lambda: first(q="0000000000000000")),
        }
        assert json.loads(read())["total"] == args.rows
        assert json.loads(read(q="0000000000000000"))["total"] == 1
        store.close()
    for key, stat in results.items():
        if isinstance(stat, dict):
            print(key, stat["bytes"], "bytes", stat["median_ms"], "ms")
    if args.output:
        args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
