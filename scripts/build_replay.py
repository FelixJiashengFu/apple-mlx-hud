"""Package the bilingual replay as a standalone file. No model or HTTP runtime is bundled."""

import base64
import hashlib
import json
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "mlx_hud/web"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
FILENAME = f"MLX-HUD-{VERSION}-Replay.html"


def recordings():
    traces = {}
    studies = []
    for filename, demo in [("prefix-repeated", "demo-prefix"), ("m2", "demo")]:
        doc = json.loads((ROOT / f"docs/benchmarks/{filename}.json").read_text())
        examples = json.loads((WEB / f"{demo}.json").read_text())["studies"]
        if doc["studies"] != examples:
            raise ValueError(f"Stale study: {filename}")
        studies.extend(examples)
        for row in doc["runs"]:
            if row["status"] == "done":
                traces[row["id"]] = row["stamps"]
    for study in studies:
        for pair in study["pairs"]:
            for key in ("a", "b"):
                side = pair[key]
                if len(traces[side["id"]]) != side["tokens"]:
                    raise ValueError("Incomplete timing data")
    if traces != json.loads((WEB / "demo-traces.json").read_text()):
        raise ValueError("Regenerate demo-traces.json from the recorded timing files")
    return {"studies": studies, "traces": traces}


def build(destination):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "replay.js"
        subprocess.run(
            [
                "deno",
                "bundle",
                "--no-config",
                "--no-remote",
                "--no-npm",
                "--no-lock",
                "--platform",
                "browser",
                "--format",
                "iife",
                "--minify",
                "--output",
                path,
                "scripts/portable.js",
            ],
            cwd=ROOT,
            check=True,
        )
        script = path.read_text().replace("</script", "<\\/script")
    data = json.dumps(recordings(), separators=(",", ":"), ensure_ascii=False).replace(
        "<", "\\u003c"
    )
    style = "\n".join((WEB / f).read_text() for f in ("style.css", "replay.css", "glass.css"))
    mark = (
        (WEB / "mark.svg")
        .read_text()
        .replace('width="40" height="40"', 'width="34" height="34" aria-hidden="true"')
    )
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    output = destination / FILENAME
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(
        f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; connect-src 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark">
<title>MLX HUD · Offline replay · 离线回放</title><style>{style}</style></head>
<body><div class="rp-standalone">
<header><h1 class="brand">{mark} MLX <b>HUD</b><span id="subtitle"></span></h1>
<button class="secondary" id="lang" type="button">English</button></header>
<main id="viewer"></main>
<details><summary id="summary"></summary><p id="method"></p><p id="local"></p></details>
<footer><span>MLX HUD v{VERSION}</span><span id="privacy"></span></footer>
</div>
<script type="application/json" id="measurements">{data}</script>
<script>{script}</script></body></html>
""",
        encoding="utf-8",
    )
    return output


if __name__ == "__main__":
    print(build(ROOT / "dist"))
