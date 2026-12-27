"""Compare local service startup through the first successful state response."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from statistics import median
from subprocess import PIPE, Popen
from time import perf_counter
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    outputs = {"old": [], "new": []}
    for key in ("old", "new", "new", "old", "new", "old", "old", "new"):
        src = Path(__file__).resolve().parents[1] if key == "new" else args.baseline.resolve()
        with tempfile.TemporaryDirectory() as data:
            start = perf_counter()
            proc = Popen(
                [
                    sys.executable,
                    "-s",
                    "-B",
                    "-u",
                    "-m",
                    "mlx_hud",
                    "serve",
                    "--port",
                    "0",
                    "--data",
                    data,
                ],
                cwd=src,
                stdout=PIPE,
                text=True,
            )
            try:
                url = proc.stdout.readline().strip()
                assert url.startswith("http://127.0.0.1:")
                with urlopen(url + "api/state?view=monitor", timeout=5) as res:
                    info = json.load(res)
                assert info["models"] and info["resident"] is None
                ms = round((perf_counter() - start) * 1000, 2)
                outputs[key].append(ms)
                print(key, info["version"], ms)
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                proc.stdout.close()
    print("Median", {key: median(v) for key, v in outputs.items()})
    args.output.write_text(json.dumps(outputs, indent=2) + "\n")


if __name__ == "__main__":
    main()
