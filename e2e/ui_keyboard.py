"""Keyboard-only checks: tag a building and calibrate the grid without a mouse; budget dialog Escape + focus trap.

The budget-dialog part needs the backend started with MAX_LLM_CALLS_PER_RUN=4 (see e2e/README.md);
it is skipped otherwise.
"""
import os
import tempfile

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from checks import check, check_ui, finish
from config import UI




png = os.path.join(tempfile.gettempdir(), "kb_base.png")
Image.new("RGB", (900, 600), (90, 130, 60)).save(png)

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 900})
    page.goto(UI + "/battle")
    page.get_by_role("button", name="Use demo army").click()
    page.locator("input[type=file]").set_input_files(png)
    expect(page.locator(".bp-marker")).to_have_count(7, timeout=10000)

    # keyboard tagging
    page.get_by_label("Tag by clicking the image").check()
    page.get_by_role("application").focus()
    for _ in range(10):
        page.keyboard.press("ArrowLeft")
    page.keyboard.press("Shift+ArrowUp")
    page.keyboard.press("Enter")
    expect(page.locator(".bp-marker")).to_have_count(8)
    check("Keyboard: arrows + Enter tags a building", page.locator(".bp-confirmed").count() == 1)
    page.get_by_label("Tag by clicking the image").uncheck()

    # keyboard calibration: 4 corners
    page.get_by_role("button", name="Re-calibrate grid").click()
    app = page.get_by_role("application")
    app.focus()
    moves = [("ArrowUp", 9), ("ArrowRight", 9), ("ArrowDown", 18), ("ArrowLeft", 18)]
    for key, n in moves:
        for _ in range(n):
            page.keyboard.press("Shift+" + key)
        page.keyboard.press("Enter")
    check_ui("Keyboard: 4-corner grid calibration", lambda: expect(page.get_by_text("grid: manual")).to_be_visible())

    # budget dialog (only when the backend runs with a tiny call cap)
    page.get_by_role("button", name="Confirm and analyze").click()
    page.wait_for_timeout(3000)
    dialog = page.get_by_role("dialog")
    if dialog.count():
        expect(page.get_by_role("button", name="Confirm to continue")).to_be_focused()
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        check("Dialog: focus stays inside (trap)", dialog.evaluate("d => d.contains(document.activeElement)"))
        page.keyboard.press("Escape")
        check_ui("F-10 budget dialog: Escape cancels the run", lambda: expect(dialog).to_have_count(0))
    else:
        print("SKIP  budget dialog checks (start the backend with MAX_LLM_CALLS_PER_RUN=4)")
    b.close()

finish("keyboard checks")
