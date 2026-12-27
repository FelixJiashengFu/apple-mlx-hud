"""Use a different question for each hit. Verify against a fresh pass on the same input."""

import argparse
import json
import sys
from pathlib import Path
from statistics import median


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from mlx_hud.catalog import discover
    from mlx_hud.engine import Engine
    from mlx_hud.jobs import ROWS, TASKS, validate

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    models = discover()
    engine = Engine()
    large = "Qwen3-4B-4bit"
    small = "Qwen3-0.6B-4bit"

    def run(n, scope, model=large, other=False):
        text = []
        row = {}
        prompt = TASKS["lookup"][0].replace("entire line for S043", f"entire line for S{n:03d}")
        job = {
            "model": model,
            "prompt": prompt,
            "max_tokens": 48,
            "expected": ROWS.splitlines()[n - 1],
            "mode": "reuse",
            "cache_scope": scope,
        }
        if other:
            job = {
                "model": model,
                "task": "correction",
                "mode": "reuse",
                "cache_scope": scope,
                "max_tokens": 40,
            }

        def emit(kind, **data):
            if kind == "text":
                text.append(data["text"])
            elif kind == "result":
                row.update(data["row"])

        engine.run(validate(job, models, "run", "api"), emit)
        assert "cache_scope" not in row
        print(
            model,
            n,
            row["reused_tokens"],
            row["computed_tokens"],
            row["ttft_ms"],
            row["duration_ms"],
            row["check"],
            flush=True,
        )
        return row, "".join(text)

    scope = "experiment-0"
    initial, _ = run(43, scope)
    assert initial["reused_tokens"] == 0
    pairs = []
    for n in (44, 17, 56, 32):
        hit, b = run(n, scope)
        scope = f"experiment-{n}"
        cold, a = run(n, scope)
        assert cold["reused_tokens"] == 0
        assert 0 < hit["reused_tokens"] < hit["input_tokens"] - 1
        assert hit["computed_tokens"] + hit["reused_tokens"] == hit["input_tokens"]
        pairs.append(
            {
                "question": n,
                "fresh": cold,
                "reuse": hit,
                "same": (a == b),
                "speedup": round(cold["duration_ms"] / hit["duration_ms"], 4),
            }
        )
    different, _ = run(0, scope, other=True)
    other_model, _ = run(0, scope, small, other=True)
    new_scope, _ = run(0, "independent", small, other=True)
    assert all(r["reused_tokens"] == 0 for r in (different, other_model, new_scope))
    print("Changed material, model and scope all missed")
    out = {
        "device": engine.device["device_name"],
        "pairs": pairs,
        "same": sum(p["same"] for p in pairs),
        "passed": sum(p[k]["check"] for p in pairs for k in ["fresh", "reuse"]),
        "median_speedup": median(p["speedup"] for p in pairs),
    }
    print(out["same"], out["passed"], out["median_speedup"])
    args.output.write_text(json.dumps(out, indent=2) + "\n")
    assert out["same"] == len(pairs)


if __name__ == "__main__":
    main()
