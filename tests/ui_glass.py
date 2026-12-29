"""The glass follows the reader's settings and is never redrawn while tokens arrive."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def main():
    from mlx_hud.runtime import Runtime
    from mlx_hud.server import create_app

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / ".work/glass-checks")
    args = p.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    source = json.loads((ROOT / "docs/benchmarks/m2.json").read_text())
    runtime = Runtime()
    runtime.models = {}
    for row in source["runs"]:
        runtime.store.record(row)
    for study in source["studies"]:
        runtime.store.study(study)
    runner = web.AppRunner(create_app(runtime), access_log=None, shutdown_timeout=1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    base = f"http://127.0.0.1:{runner.addresses[0][1]}/"
    errors = []
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome", headless=True)
            page = await browser.new_page(viewport={"width": 1320, "height": 900})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            cdp = await page.context.new_cdp_session(page)
            loc = page.locator

            async def system(transparency="no-preference", contrast="no-preference"):
                features = [
                    {"name": "prefers-reduced-transparency", "value": transparency},
                    {"name": "prefers-contrast", "value": contrast},
                ]
                await cdp.send("Emulation.setEmulatedMedia", {"features": features})
                await page.wait_for_timeout(120)

            async def root():
                return set((await page.evaluate("document.documentElement.className")).split())

            async def draws():
                return int(await loc("#glass").get_attribute("data-draws"))

            await system()
            await page.goto(base)
            await expect(loc("#kpis")).to_be_visible()
            await page.wait_for_timeout(300)
            assert await root() == {"glass"}
            await expect(loc("nav > .lens")).to_have_count(1)
            await page.screenshot(path=args.output / "glass.png")

            # The lens keeps flowing although the new view and its data rebuild the bar.
            await loc("nav a[href='#history']").click()
            await expect(loc("#records")).to_be_visible()
            await page.wait_for_timeout(90)
            flowing = "document.querySelector('nav > .lens').getAnimations().length"
            assert await page.evaluate(flowing) == 1
            await page.wait_for_timeout(400)
            assert await page.evaluate(flowing) == 0
            await loc("nav a[href='#monitor']").click()
            await expect(loc("#kpis")).to_be_visible()

            # Follow the system live, in both directions.
            await system(transparency="reduce")
            assert await root() == {"solid"}
            await expect(loc("#glass")).to_have_count(0)
            await page.screenshot(path=args.output / "solid.png")
            await system(contrast="more")
            assert await root() == {"solid"}

            # An explicit choice outranks the system, and survives a reload.
            await loc("[data-do=settings]").first.click()
            await expect(loc(".choice + .note")).to_be_visible()
            await loc('[data-do="material:glass"]').click()
            await expect(loc(".choice + .note")).to_have_count(0)
            assert await root() == {"glass"}
            await page.reload()
            await expect(loc("#kpis")).to_be_visible()
            assert await root() == {"glass"}
            await loc("[data-do=settings]").first.click()
            await loc('[data-do="material:solid"]').click()
            assert await root() == {"solid"}
            await system()
            assert await root() == {"solid"}
            await loc('[data-do="material:auto"]').click()
            assert await root() == {"glass"}
            await page.keyboard.press("Escape")

            # A timed request must not make the interface draw glass or recompute a blur.
            sample = next(r for r in source["runs"] if r["task"] == "explain" and not r["draft"])
            row = {
                k: sample[k] for k in ("created", "input_tokens", "model", "task", "mode", "source")
            }
            row.update(id="live", side="", draft=None, limit=4096, stamps=[], samples=[])
            active = {"phase": "prefill", "model": row["model"], "key": "k", "pairs": 0, "row": row}
            runtime.publish("phase", active=active)
            await page.wait_for_timeout(400)
            blur = "getComputedStyle(document.querySelector('header')).backdropFilter"
            assert await page.evaluate(blur) == "none"
            before = await draws()
            segment = await loc("#trace").element_handle()
            for n in (4, 8, 12, 16):
                runtime.publish("phase", active={**active, "processed": n})
            await expect(loc("#progress .mono")).to_have_text(f"16 / {row['input_tokens']}")
            assert await segment.evaluate("el => el.isConnected"), "Prefill replaced the chart"
            await loc("[data-do=expand]").click()
            for i in range(30):
                n = 8 * (i + 1)
                stamps = [400 + k * 30 for k in range(n - 8, n)]
                values = {"tokens": n, "ttft_ms": 400, "decode_tps": 33.2, "gap_p95_ms": 31}
                values.update(
                    duration_ms=stamps[-1], peak_bytes=1, active_bytes=1, kv_bytes=1, prefill_tps=1
                )
                runtime.publish(
                    "sample",
                    key="k",
                    sample=[n, 2**31, 0, 2**20, 2**31],
                    stamps=stamps,
                    values=values,
                )
                await asyncio.sleep(0.04)
            await expect(loc("#kpis")).to_contain_text("240")
            await expect(loc("#wide-plot .times")).to_contain_text("7.57 s")
            # A constant 30 ms cadence has zero bounding-box height even with a visible stroke.
            await expect(loc("#wide-trace svg")).to_be_visible()
            assert await loc("#wide-trace .series").evaluate(
                "e => e.getTotalLength() > 0 && e.getBoundingClientRect().width > 400"
            )
            await loc("#wide-trace").press("End")
            await expect(loc("#wide-trace .tip")).to_contain_text("#240")
            await page.keyboard.press("Escape")
            changed = await draws() - before
            assert changed <= 1, f"{changed} redraws. The first token may change a panel once."
            settled = await draws()
            runtime.publish("refresh")
            await page.wait_for_timeout(300)
            assert await page.evaluate(blur) != "none"

            # Views and widths: no overflow, and the canvas always covers the page.
            for view in ("lab", "history", "mini", "monitor"):
                await page.evaluate("(v) => { location.hash = v }", view)
                for width in (1320, 760, 390, 320):
                    await page.set_viewport_size({"width": width, "height": 860})
                    await page.wait_for_timeout(90)
                    fits, covers = await page.evaluate(
                        """() => { const c = document.querySelector('#glass').getBoundingClientRect(), d = document.documentElement
                        return [d.scrollWidth <= innerWidth, c.top + scrollY === 0 && c.height >= d.scrollHeight - 1] }"""
                    )
                    assert fits and covers, (view, width, fits, covers)
            assert await draws() > settled
            assert not errors, errors
            print("PASS. Redraws while 240 tokens arrived:", changed)
            await browser.close()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
