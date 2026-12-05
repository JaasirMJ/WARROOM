"""Judges' demo (D-43): one click runs all twelve stages against the live backend, with no errors."""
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
    check_ui("Demo page opens", lambda: expect(page.get_by_role("heading", name="Live demo: WARROOM end to end")).to_be_visible())
    page.get_by_label("Seconds per stage").select_option("4")
    page.get_by_role("button", name="▶ Start demo").click()
    steps = page.locator(".demo-step")
    deadline = time.time() + 180
    while time.time() < deadline:
        classes = [steps.nth(i).get_attribute("class") or "" for i in range(steps.count())]
        if all("demo-done" in c for c in classes) or any("demo-error" in c for c in classes):
            break
        time.sleep(0.5)
    done = sum("demo-done" in c for c in classes)
    alert = page.locator(".demo-stage [role=alert]")
    check("D-43 all 12 demo stages complete against the backend", done == 12,
          f"{done}/12" + (f": {alert.inner_text()}" if alert.count() else ""))
    check_ui("D-43 completion message", lambda: expect(page.get_by_text("Demo complete")).to_be_visible())
    check("D-43 no page errors during the demo", not errors, "; ".join(errors)[:200])
    browser.close()

finish("demo checks")
