"""Judges' demo (D-43/D-44): the autopilot drives the real app from sign-in to the dashboard with no errors."""
import re
import time

from playwright.sync_api import expect, sync_playwright

from checks import check, check_ui, finish
from config import UI as BASE

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/demo")
    check_ui("Demo launcher opens", lambda: expect(page.get_by_role("heading", name="Live demo: WARROOM on autopilot")).to_be_visible())
    page.get_by_label("Speed").select_option("2")
    page.get_by_role("button", name="▶ Start the demo").click()
    seen: set[str] = set()
    text = ""
    deadline = time.time() + 300
    while time.time() < deadline:
        bar = page.locator(".ap-bar")
        text = bar.inner_text() if bar.count() else ""
        m = re.search(r"(\d+)/\d+ ·", text)
        if m:
            seen.add(m.group(1))
        if "Demo complete" in text or "Stopped:" in text:
            break
        time.sleep(0.3)
    check("D-44 autopilot reaches the end of the demo", "Demo complete" in text, text.replace("\n", " ")[:200])
    check("D-44 autopilot visited every stage", len(seen) >= 12, f"{len(seen)} stages seen")
    check("D-44 demo ends on the real dashboard with this run in history",
          page.get_by_role("heading", name="Battle history").is_visible() and page.locator(".history-list li").count() > 0)
    check("D-44 no page errors during the demo", not errors, "; ".join(errors)[:200])
    browser.close()

finish("demo checks")
