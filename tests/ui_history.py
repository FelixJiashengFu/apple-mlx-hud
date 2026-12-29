"""Check history navigation, interval exports, linked traces and comparisons in isolated Chrome."""

import argparse
import asyncio
import csv
import io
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

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / ".work/history-checks")
    parser.add_argument("--axe", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    service = Runtime()
    service.models = {}
    for name in ("m2", "prefix-repeated"):
        data = json.loads((ROOT / "docs/benchmarks" / f"{name}.json").read_text())
        for row in data["runs"]:
            service.store.record(row)
        for study in data["studies"]:
            service.store.study(study)
    runner = web.AppRunner(create_app(service), access_log=None, shutdown_timeout=1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    base = f"http://127.0.0.1:{runner.addresses[0][1]}"
    issues = []
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome", headless=True)
            page = await browser.new_page(viewport={"width": 1350, "height": 910})
            page.set_default_timeout(8000)
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.on("console", lambda m: issues.append(m.text) if m.type == "error" else None)
            if args.axe:
                await page.add_init_script(path=args.axe)
            loc = page.locator
            cdp = await page.context.new_cdp_session(page)
            await cdp.send(
                "Emulation.setEmulatedMedia",
                {"features": [{"name": "prefers-reduced-transparency", "value": "no-preference"}]},
            )

            async def ready():
                await expect(loc("#records")).to_have_attribute("aria-busy", "false")

            async def choose(name, value):
                await loc("#" + name).select_option(value)
                await ready()

            async def audit(name):
                if not args.axe:
                    return
                result = await page.evaluate("""async()=> (await axe.run(document,
                    {runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']})).violations
                    .map(v=>[v.id,v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])])""")
                if result:
                    issues.append([name, result])

            async def capture(name, widths=(1350, 1024, 768, 390, 320)):
                await page.mouse.move(0, 0)
                for width in widths:
                    await page.set_viewport_size({"width": width, "height": 910})
                    await page.evaluate(
                        "new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))"
                    )
                    assert await page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    ), (
                        name,
                        width,
                        await page.evaluate("""[document.documentElement.scrollWidth,
                    [...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth)
                    .slice(0, 8).map(e=>[e.tagName, e.className?.baseVal||e.className, e.getBoundingClientRect().right])]"""),
                    )
                    if await loc("dialog").is_visible():
                        assert await loc("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (
                            name,
                            width,
                        )
                    if width in (1350, 320, 768):
                        await page.screenshot(
                            path=args.out / f"{name}-{width}.png", animations="disabled"
                        )
                await page.set_viewport_size({"width": 1350, "height": 910})

            async def close():
                await page.keyboard.press("Escape")
                await expect(loc("dialog")).not_to_be_visible()

            async def export_csv():
                await loc("[data-do=export]").click()
                async with page.expect_download() as pending:
                    await loc("dialog a[href^='/api/export.csv?']").click()
                content = (await (await pending.value).path()).read_text(encoding="utf-8-sig")
                await close()
                return list(csv.DictReader(io.StringIO(content)))

            try:
                await page.goto(base + "/#history")
                await ready()
                await expect(loc("#records tbody tr")).to_have_count(15)
                await expect(loc("#match-count")).to_contain_text("48")
                await capture("history")
                await audit("history")
                await choose("metric", "gap_max_ms")
                await choose("sort", "high")
                await expect(loc("#records th")).to_have_count(11)
                assert (await loc(".bin:not(:disabled)").count()) > 1
                largest_bin = loc(".bin:not(:disabled)").last
                tally = int(
                    (await largest_bin.get_attribute("aria-label")).split(" · ")[-1].split(" ")[0]
                )
                await largest_bin.click()
                await ready()
                await expect(loc("#interval .interval")).to_be_visible()
                assert len(await export_csv()) == tally
                await loc("[data-history=clear]").click()
                await ready()
                await expect(loc("#match-count")).to_contain_text("48")
                await choose("filter", "draft")
                await expect(loc("#match-count")).to_contain_text("11")
                await loc("[data-history=reset]").click()
                await ready()
                assert len(await export_csv()) == 48
                await loc("#query").fill("中文解释")
                await ready()
                await choose("metric", "gap_max_ms")
                await choose("sort", "high")
                first = await loc(".pick").first.input_value()
                row = service.store.get(first)
                stamps = row["stamps"]
                n = max(range(1, len(stamps)), key=lambda i: stamps[i] - stamps[i - 1]) + 1
                await loc('[data-do^="inspect:"]').first.click()
                await expect(loc("#wide-trace .tip")).to_contain_text(f"#{n} ·")
                await expect(loc("#wide-trace")).to_have_attribute("data-zoom", str(n))
                await capture("gap")
                await audit("gap")
                await loc("#wide-trace").press("Home")
                await expect(loc("#wide-trace .tip")).to_contain_text(f"#{max(2, n - 12)} ·")
                await loc('[data-do="unzoom"]').click()
                await loc("#wide-trace").press("End")
                await expect(loc("#wide-trace .tip")).to_contain_text(f"#{len(stamps)} ·")
                await close()
                await loc("[data-history=reset]").click()
                await ready()
                await loc(".pick").nth(0).check()
                await expect(loc(".selection-chip")).to_have_count(1)
                await loc("[data-history=next]").click()
                await ready()
                await loc(".pick").nth(0).check()
                await expect(loc(".selection-chip")).to_have_count(2)
                await loc("[data-do=compare]").click()
                await expect(loc("#local-replay .rp-lane")).to_have_count(2)
                await expect(loc("#local-replay .rp-heading strong")).to_have_count(0)
                await loc("[data-replay=align-first]").click()
                await loc(".rp-controls input").press("Home")
                assert min(map(int, await loc(".rp-count em").all_text_contents())) >= 1
                await capture("compare")
                await audit("compare")
                await close()
                await loc("[data-do=unpick]").click()
                await loc("nav a[href='#lab']").click()
                await loc(".pair").first.click()
                await expect(loc(".rp-heading strong")).to_be_visible()
                await expect(loc("#local-replay .rp-lane")).to_have_count(2)
                await loc('[data-replay="align-first"]').click()
                await capture("paired")
                await close()
                await loc("[data-do=lang]").click()
                await loc("nav a[href='#history']").click()
                await ready()
                await capture("history-en")
                await loc("#query").fill("Explanation")
                await ready()
                await choose("metric", "gap_max_ms")
                await choose("sort", "high")
                await expect(loc(".pick").first).to_have_value(first)
                await loc('[data-do^="inspect:"]').first.click()
                await capture("gap-en")
                await close()
                await loc("[data-history=reset]").click()
                await ready()
                await loc(".pick").nth(0).check()
                await loc(".pick").nth(1).check()
                await loc("[data-do=compare]").click()
                await capture("compare-en")
                await close()
                await loc("nav a[href='#monitor']").click()
                await expect(loc("#trace .series")).to_be_visible()
                await capture("monitor")
                # Add rows only after all reference screenshots, never to the user's ledger.
                for i in range(550):
                    service.store.record(
                        dict(row, id=f"generated-{i}", created=row["created"] + 10000 + i)
                    )
                await page.keyboard.press("/")
                await expect(loc("#query")).to_be_focused()
                await ready()
                await loc("#query").fill("no match")
                await loc("#query").fill(first)
                await ready()
                await expect(loc(".pick")).to_have_count(1)
                await expect(loc(".pick")).to_have_value(first)
                await loc("#query").fill("not found")
                await ready()
                await expect(loc("#records tbody")).to_have_count(0)
                assert not issues, issues
                print(
                    "PASS. Full history, 48 original rows, interval CSV, long gaps, multi-page compare, paired replay, 598-row search."
                )
            except BaseException:
                print("Issues", issues)
                await page.screenshot(path=args.out / "failure.png")
                raise
            finally:
                await browser.close()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
