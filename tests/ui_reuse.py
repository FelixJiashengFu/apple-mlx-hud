"""Live prefix, docked response and chart checks. Point only at a test service."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18471)
    parser.add_argument("--output", type=Path, default=Path(".work/v11/reuse-qa"))
    parser.add_argument("--model", default="Qwen3-0.6B-4bit")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    base = f"http://127.0.0.1:{args.port}"

    def state():
        with urlopen(base + "/api/state", timeout=5) as res:
            return json.load(res)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1320, "height": 759})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
        el = page.locator

        def action(op, root=""):
            el(f'{root} [data-do="{op}"]').first.click()

        def capture(name):
            page.wait_for_timeout(180)
            page.screenshot(path=args.output / (name + ".png"))
            assert page.evaluate("document.body.scrollWidth <= innerWidth"), name

        def finish():
            expect(el('dialog.readout [data-do^="detail:"]')).to_be_visible(timeout=120000)
            expect(el(".prefix-strip")).to_be_visible()
            page.wait_for_timeout(150)
            return state()["last"]

        try:
            page.goto(base)
            expect(el("#top nav")).to_be_visible()
            action("new-run")
            el("[name=model]").select_option(args.model)
            el("[name=mode]").select_option("reuse")
            el("[name=task]").select_option("lookup")
            el("[name=max_tokens]").fill("48")
            el("[name=prompt]").focus()
            page.keyboard.press("Control+Enter")
            expect(el("dialog.readout[open]")).to_be_visible(timeout=12000)
            expect(el("#prefix-info")).to_be_visible(timeout=60000)
            action("chart:memory", "#main")
            expect(el('#main [data-do="chart:memory"]')).to_have_attribute("aria-pressed", "true")
            capture("processing")
            r = finish()
            assert r["reused_tokens"] == 0 and r["prefix_status"] == "ready"
            assert r["computed_tokens"] == r["input_tokens"]
            print("Fresh", r["tokens"], r["check"], r["duration_ms"])
            action("chart:speed", "#main")
            capture("full")
            times = el(".times").first.inner_text()
            action("focus-time", "#main")
            expect(el("#trace .flag")).to_have_count(0)
            assert el(".times").first.inner_text() == times
            assert "+" in el("#trace").inner_text()
            capture("focus")
            action("edit-run", "dialog")
            before = el("textarea[name=prompt]").input_value()
            assert "entire line for S043" in before
            el("textarea[name=prompt]").fill(
                before.replace("entire line for S043", "entire line for S044")
            )
            el("textarea[name=expected]").fill(
                next(line for line in before.splitlines() if line.startswith("S044"))
            )
            el("#submit-run").click()
            hit = finish()
            print(
                "Changed",
                hit["reused_tokens"],
                hit["computed_tokens"],
                hit["check"],
                hit["duration_ms"],
            )
            assert 0 < hit["reused_tokens"] < hit["input_tokens"] - 1
            assert hit["computed_tokens"] + hit["reused_tokens"] == hit["input_tokens"]
            assert state()["resident"]["prefix_tokens"] == hit["input_tokens"]
            if args.model == "Qwen3-4B-4bit":
                assert hit["check"] and r["check"]
            capture("changed")
            for width, height in [(1440, 960), (1024, 768), (768, 1024), (390, 844), (320, 750)]:
                page.set_viewport_size({"width": width, "height": height})
                capture("result-" + str(width))
                assert el("dialog").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
                assert el(".answer-foot").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
            page.keyboard.press("Escape")
            expect(el("dialog")).not_to_be_visible()
            page.set_viewport_size({"width": 1380, "height": 940})
            el("nav a[href='#lab']").click()
            expect(el("#studies")).to_be_visible()
            labels = el("#studies option").all_text_contents()
            idx = next((i for i, l in enumerate(labels) if "前缀复用" in l), None)
            if idx is not None:
                el("#studies").select_option(index=idx)
                expect(el(".lab-summary")).to_contain_text("输入复用率")
                capture("lab")
            action("prefix-test")
            expect(el("select[name=mode]")).to_have_value("reuse")
            expect(el("select[name=task]")).to_have_value("lookup")
            expect(el("input[name=max_tokens]")).to_have_value("40")
            page.keyboard.press("Escape")
            el("nav a[href='#monitor']").click()
            action("settings")
            expect(el("dialog")).to_contain_text("已保留前缀")
            action("release", "dialog")
            expect(el("dialog")).not_to_contain_text("已保留前缀")
            assert not state()["resident"]
            assert not errors, errors
            print("PASS")
        except Exception:
            print("ERRORS", errors)
            page.screenshot(path=args.output / "failed.png")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
