"""Test the portable file offline and a first-run dashboard with an empty in-memory catalog."""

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
    from mlx_hud import __version__
    from mlx_hud.runtime import Runtime
    from mlx_hud.server import create_app

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / ".work/replay-checks")
    p.add_argument("--file", type=Path, default=ROOT / f"dist/MLX-HUD-{__version__}-Replay.html")
    p.add_argument("--axe", type=Path)
    args = p.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    runtime = Runtime()
    runtime.models = {}
    runner = web.AppRunner(
        create_app(runtime), access_log=None, handler_cancellation=True, shutdown_timeout=1
    )
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    endpoint = f"http://127.0.0.1:{runner.addresses[0][1]}"
    errors = []

    async def capture(page, filename):
        await page.mouse.move(0, 0)
        await page.wait_for_timeout(90)
        await page.screenshot(path=args.output / (filename + ".png"), full_page=True)
        assert await page.evaluate("document.documentElement.scrollWidth<=innerWidth"), filename

    async def check_a11y(page):
        if not args.axe:
            return
        issues = await page.evaluate(
            """async()=> (await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']})).violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])])"""
        )
        if issues:
            errors.extend(issues)

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, channel="chrome")
            try:
                for empty in (False, True):
                    page = await browser.new_page(viewport={"width": 1250, "height": 860})
                    page.set_default_timeout(5000)
                    if args.axe:
                        await page.add_init_script(path=args.axe)
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on(
                        "console",
                        lambda m: errors.append(m.text[:180]) if m.type == "error" else None,
                    )
                    if not empty:
                        await page.context.set_offline(True)
                        page.on(
                            "request",
                            lambda r: (
                                errors.append("Unexpected network request")
                                if not r.url.startswith("file:")
                                else None
                            ),
                        )
                    await page.goto(endpoint if empty else args.file.resolve().as_uri())
                    loc = page.locator
                    await expect(loc(".rp-board")).to_be_visible()
                    if empty:
                        await capture(page, "first-run")
                        await check_a11y(page)
                        await loc("#main [data-do=sample]").first.click()
                        await expect(loc("dialog #sample-list")).to_be_visible()
                        await capture(page, "in-app")
                        await page.keyboard.press("Escape")
                        await expect(loc("dialog")).not_to_be_visible()
                        await page.set_viewport_size({"width": 320, "height": 730})
                        await capture(page, "first-mobile")
                        assert (
                            not runtime.store.rows(1)
                            and not runtime.store.studies()
                            and not runtime.worker
                        )
                    else:
                        await capture(page, "replay-zh")
                        await check_a11y(page)
                        await loc("#lang").click()
                        await capture(page, "replay-en")
                        await expect(loc(".rp-rate")).to_be_visible()
                        await expect(loc("#sample-list option")).to_have_count(7)
                        for w in [1024, 768, 390, 320]:
                            await page.set_viewport_size({"width": w, "height": 850})
                            await capture(page, "offline-" + str(w))
                        await page.set_viewport_size({"width": 1280, "height": 950})
                        await loc("[data-replay=play]").click()
                        await expect(loc("[data-replay=play]")).to_have_attribute(
                            "aria-pressed", "true"
                        )
                        await loc("[data-replay=play]").click()
                        await expect(loc("[data-replay=play]")).to_have_attribute(
                            "aria-pressed", "false"
                        )
                        samples = json.loads((ROOT / "mlx_hud/web/demo-prefix.json").read_text())[
                            "studies"
                        ]
                        samples.extend(
                            json.loads((ROOT / "mlx_hud/web/demo.json").read_text())["studies"]
                        )
                        stamps = json.loads((ROOT / "mlx_hud/web/demo-traces.json").read_text())
                        count = 0
                        for i, study in enumerate(samples):
                            await loc("#sample-list").select_option(index=i)
                            for j, pair in enumerate(study["pairs"]):
                                await loc(".rp-trial").select_option(index=j)
                                for action, when in [
                                    ("first-a", stamps[pair["a"]["id"]][0]),
                                    ("first-b", stamps[pair["b"]["id"]][0]),
                                    ("end", max(pair[k]["duration_ms"] for k in "ab")),
                                ]:
                                    await loc('[data-replay="' + action + '"]').click()
                                    values = await loc(".rp-count em").all_text_contents()
                                    expected = [
                                        str(
                                            sum(
                                                v <= when or when >= pair[k]["duration_ms"]
                                                for v in stamps[pair[k]["id"]]
                                            )
                                        )
                                        for k in "ab"
                                    ]
                                    assert expected == values, (i, j, action, expected, values)
                                count += 1
                                await loc('[data-replay="align-first"]').click()
                                await loc("input[type=range]").press("Home")
                                counts = await loc(".rp-count em").all_text_contents()
                                assert all(int(n) >= 1 for n in counts)
                                for k, side in enumerate("ab"):
                                    raw = stamps[pair[side]["id"]]
                                    if len(raw) < 2:
                                        continue
                                    longest = max(
                                        range(1, len(raw)), key=lambda i: raw[i] - raw[i - 1]
                                    )
                                    await loc(f'[data-replay="gap-{k}"]').click()
                                    probe = await loc(".rp-delta").nth(k).inner_text()
                                    assert f"#{longest + 1} " in probe, (probe, longest)
                                await loc('[data-replay="align-start"]').click()
                        await loc("input[type=range]").press("Home")
                        assert await loc(".rp-count em").all_text_contents() == ["0", "0"]
                        await loc("input[type=range]").press("ArrowRight")
                        assert sum(map(int, await loc(".rp-count em").all_text_contents())) >= 1
                        print("Verified paired timestamps", count, flush=True)
                        assert count == 24
                        await loc("input[type=file]").set_input_files(
                            ROOT / "docs/benchmarks/prefix-repeated.json"
                        )
                        await expect(loc(".rp-origin")).to_contain_text("prefix-repeated.json")
                        await capture(page, "loaded")
                        await loc("input[type=file]").set_input_files(
                            ROOT / "docs/benchmarks/monitor-overhead.json"
                        )
                        await expect(loc(".rp-warning")).to_be_visible()
                        await loc("[data-replay=reset]").click()
                        await expect(loc("#sample-list option")).to_have_count(7)
                    await page.close()
                assert not errors, errors
                print(
                    "PASS. Offline, live, empty catalog, both languages, widths, import and rejection."
                )
            finally:
                await browser.close()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
