"""Optional end-to-end QA. Requires a local test service and Playwright."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--port", type=int, default=18471)
p.add_argument("--axe", type=Path)
p.add_argument("--generate", action="store_true")
p.add_argument("--out", type=Path, default=Path(".work/ui"))
a = p.parse_args()
a.out.mkdir(exist_ok=True, parents=True)
base = f"http://127.0.0.1:{a.port}"
issues = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1400, "height": 980}, accept_downloads=True)
    if a.axe:
        page.add_init_script(path=a.axe)
    page.on("pageerror", lambda e: issues.append(str(e)))
    page.on(
        "console",
        lambda msg: issues.append(msg.text[:200]) if msg.type in ("warning", "error") else None,
    )
    page.on("response", lambda r: issues.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.set_default_timeout(7500)
    loc = page.locator

    def click(name, scope=""):
        loc(f'{scope} [data-do="{name}"]').first.click()

    def close():
        page.keyboard.press("Escape")
        expect(loc("dialog")).not_to_be_visible()

    def capture(name, full=True):
        page.screenshot(path=a.out / f"{name}.png", full_page=full)
        print(name, "width", page.evaluate("document.body.scrollWidth"), flush=True)

    def audit(name):
        if not a.axe:
            return
        report = page.evaluate("""async()=> (await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']})).violations
            .map(v=>[v.id,v.nodes.slice(0,4).map(n=>[n.target,n.failureSummary])])""")
        if report:
            print(name, "axe", report)
            issues.append([name, report])

    def sizes(area):
        for w in [1440, 1024, 768, 390, 320]:
            page.set_viewport_size({"width": w, "height": 980 if w >= 768 else 810})
            page.wait_for_timeout(120)
            assert page.evaluate("document.body.scrollWidth") <= w, area
            if w in (320, 1440):
                capture(area + "-" + str(w))
        page.set_viewport_size({"width": 1360, "height": 935})

    try:
        page.goto(base)
        expect(loc("#top nav")).to_be_visible()
        print("Dashboard", loc("#main h1").inner_text())
        sizes("monitor")
        audit("monitor")
        click("chart:gap")
        click("chart:memory")
        click("chart:speed")
        click("expand")
        expect(loc("#wide-trace svg")).to_be_visible()
        loc("#wide-trace").focus()
        page.keyboard.press("ArrowLeft")
        expect(loc("#wide-trace .tip")).to_be_visible()
        close()
        click("model-info")
        close()
        click("api")
        assert base in loc("#curl").inner_text()
        close()
        click("settings")
        click("sample", "dialog")
        loc("#sample-list").select_option(index=1)
        capture("sample")
        close()
        click("new-run")
        expect(loc("#runner")).to_be_visible()
        loc("select[name=mode]").select_option("draft")
        expect(loc("#draft-fields")).to_be_visible()
        loc("select[name=task]").select_option("json")
        expect(loc("textarea[name=prompt]")).to_have_value(
            'Replace 41 by 42. Return ONLY the single line of JSON, preserving formatting. No markdown.\n{"sample":"A17","status":"ready","count":41}'
        )
        loc("textarea[name=prompt]").fill("Test prompt")
        expect(loc("select[name=task]")).to_have_value("custom")
        capture("form")
        audit("form")
        close()
        click("mini")
        expect(loc(".mini-card")).to_be_visible()
        click("mini", "#main")
        expect(loc(".plot-card")).to_be_visible()
        click("all")
        expect(loc("#records")).to_be_visible()
        sizes("history")
        audit("history")
        loc("#query").fill("no-such-id")
        expect(loc("#records tbody")).to_have_count(0)
        loc("#query").fill("")
        loc(".pick").nth(0).check()
        loc(".pick").nth(1).check()
        click("compare")
        expect(loc(".comparison")).to_be_visible()
        close()
        click("unpick")
        loc(".model-cell").nth(0).click()
        click("row-chart")
        close()
        loc("nav a[href='#lab']").click()
        expect(loc("#studies")).to_be_visible()
        index = next(
            i
            for i, label in enumerate(loc("#studies option").all_text_contents())
            if "纠错" in label and "投机" in label
        )
        loc("#studies").select_option(index=index)
        sizes("lab")
        audit("lab")
        loc(".batch").fill("100")
        print("Projection", loc(".net").inner_text())
        loc(".pair").first.click()
        click(loc("dialog [data-do^='detail:']").first.get_attribute("data-do"), "dialog")
        expect(loc("#sheet-title")).to_contain_text("请求详情")
        capture("request")
        close()
        click("lab-repeat")
        expect(loc("select[name=mode]")).to_have_value("draft")
        close()
        click("export")
        for ext in ("json", "csv"):
            with page.expect_download() as result:
                loc(f"a[href^='/api/export.{ext}?']").first.click()
            path = a.out / f"sample.{ext}"
            result.value.save_as(path)
            if ext == "json":
                bundle = json.loads(path.read_text())
                assert len(bundle["studies"]) == 1
                assert len(bundle["runs"]) == len(bundle["studies"][0]["pairs"]) * 2
            else:
                assert len(path.read_text().splitlines()) >= 3
        close()
        click("lang")
        expect(loc("#main h1")).to_have_text("Experiments")
        sizes("lab-en")
        loc("nav a[href='#monitor']").click()
        sizes("monitor-en")
        click("lang")
        if a.generate:
            click("new-run")
            loc("[name=model]").select_option("Qwen3-0.6B-4bit")
            loc("[name=task]").select_option("correction")
            loc("#submit-run").click()
            expect(loc("#answer")).to_have_text(
                "The quick brown fox jumps over the lazy dog.", timeout=120000
            )
            expect(loc("dialog [data-do^='detail:']")).to_be_visible(timeout=10000)
            capture("response")
            close()
            loc("nav a[href='#lab']").click()
            click("new-lab")
            loc("[name=model]").select_option("Qwen3-0.6B-4bit")
            loc("[name=mode]").select_option("kv")
            loc("[name=pairs]").fill("1")
            loc("#submit-run").click()
            expect(loc("#progress .progress")).to_be_visible(timeout=20000)
            expect(loc("#progress .progress")).not_to_be_visible(timeout=120000)
            expect(loc(".study-bar")).to_contain_text("1 / 1")
            capture("live-study")
            click("release")
            expect(loc("footer")).to_contain_text("模型未驻留")
        print("Issues", issues)
        assert not issues
        print("PASS")
    except Exception:
        capture("error")
        print("Issues", issues)
        raise
    finally:
        browser.close()
