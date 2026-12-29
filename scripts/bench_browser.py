"""Measure isolated Chromium's rendering work replaying exactly the same local events."""

import argparse
import asyncio
import json
import statistics
import sys
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--output", type=Path)
    p.add_argument(
        "--long", action="store_true", help="Measure the last 480 steps of a 4096-step trace"
    )
    args = p.parse_args()
    sys.path.insert(0, str(args.root.resolve()))
    from mlx_hud import __version__
    from mlx_hud.runtime import Runtime
    from mlx_hud.server import create_app

    src = json.loads((args.root / "docs/benchmarks/m2.json").read_text())
    runtime = Runtime()
    for row in src["runs"]:
        runtime.store.record(row)
    runner = web.AppRunner(
        create_app(runtime), access_log=None, handler_cancellation=True, shutdown_timeout=1
    )
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    addr = f"http://127.0.0.1:{runner.addresses[0][1]}"
    metrics = [
        "ScriptDuration",
        "LayoutDuration",
        "RecalcStyleDuration",
        "TaskDuration",
        "LayoutCount",
        "RecalcStyleCount",
    ]
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome", headless=True)
            page = await browser.new_page(viewport={"width": 1320, "height": 850})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            cdp = await page.context.new_cdp_session(page)
            await cdp.send("Performance.enable")
            # Measure the full material, whatever this Mac's accessibility settings are.
            clear = {"name": "prefers-reduced-transparency", "value": "no-preference"}
            await cdp.send("Emulation.setEmulatedMedia", {"features": [clear]})

            async def snap():
                return {
                    m["name"]: m["value"]
                    for m in (await cdp.send("Performance.getMetrics"))["metrics"]
                    if m["name"] in metrics
                }

            await page.goto(addr)
            await page.wait_for_selector("#kpis .reading")
            await asyncio.sleep(0.25)
            runs = []
            base = next(r for r in src["runs"] if r["task"] == "explain" and r["mode"] == "native")
            initial = 4096 - 480 if args.long else 0
            for j in range(3):
                row = {
                    k: base[k]
                    for k in (
                        "created",
                        "input_tokens",
                        "model",
                        "task",
                        "mode",
                        "source",
                        "side",
                        "draft",
                    )
                }
                row.update(
                    id="test" + str(j),
                    limit=4096,
                    stamps=[
                        round(base["ttft_ms"] + k * 30 + (k % 9) * 0.9, 3) for k in range(initial)
                    ],
                    samples=[],
                )
                active = {
                    "phase": "prefill",
                    "model": base["model"],
                    "key": "load" + str(j),
                    "pairs": 0,
                    "row": row,
                }
                runtime.publish("phase", active=active)
                await asyncio.sleep(0.12)
                start = await snap()
                for i in range(60):
                    n = initial + 8 * (i + 1)
                    stamps = [
                        round(base["ttft_ms"] + k * 30 + (k % 9) * 0.9, 3) for k in range(n - 8, n)
                    ]
                    runtime.publish(
                        "sample",
                        key=active["key"],
                        sample=[n, 2200000000, 0, 37748736, 2440000000],
                        stamps=stamps,
                        values={
                            "tokens": n,
                            "ttft_ms": base["ttft_ms"],
                            "decode_tps": 33.2,
                            "gap_p95_ms": 31,
                            "duration_ms": stamps[-1],
                            "peak_bytes": 2440000000,
                            "active_bytes": 2200000000,
                            "kv_bytes": 37748736,
                            "prefill_tps": 108,
                        },
                    )
                    await asyncio.sleep(0.06)
                await asyncio.sleep(0.22)
                end = await snap()
                assert f"{initial + 480:,}" in await page.locator("#kpis").inner_text()
                stats = {
                    k: round((end[k] - start[k]) * (1000 if "Duration" in k else 1), 3)
                    for k in metrics
                }
                print(j, stats, flush=True)
                runs.append(stats)
            assert not errors, errors
            out = {
                "version": __version__,
                "user_agent": browser.version,
                "samples": 60,
                "initial_tokens": initial,
                "runs": runs,
                "median": {k: statistics.median(s[k] for s in runs) for k in metrics},
            }
            print(out["median"])
            if args.output:
                args.output.write_text(json.dumps(out, indent=2) + "\n")
            await browser.close()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
