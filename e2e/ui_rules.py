"""Browser checks for the WARROOM_RULES features (mock backend). See e2e/README.md."""
import os
import tempfile

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from checks import check, check_ui, finish
from config import UI as BASE

OUT = os.environ.get("E2E_SHOTS", "e2e-screenshots")
os.makedirs(OUT, exist_ok=True)



png = os.path.join(tempfile.gettempdir(), "enemy_base2.png")
Image.new("RGB", (1200, 800), (90, 130, 60)).save(png)

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1440, "height": 950})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 4" not in m.text and "status of 5" not in m.text else None)

    page.goto(BASE + "/battle")
    page.get_by_role("button", name="Use demo army").click()
    page.get_by_label("Battle mode (RULES 1)").select_option("war")
    page.locator("input[type=file]").set_input_files(png)
    expect(page.locator(".bp-marker")).to_have_count(7, timeout=10000)
    check("R0.1 scout grid estimate shown", page.get_by_text("grid: simulated").is_visible())
    expect(page.locator("rect.bp-nodeploy").first).to_be_attached(timeout=5000)
    check("R13 overlay: no-deploy tiles + footprints + ranges + dead zones",
          page.locator("rect.bp-nodeploy").count() > 20 and page.locator("rect.bp-footprint").count() == 7
          and page.locator("circle.bp-range").count() >= 7 and page.locator("circle.bp-deadzone").count() >= 1)

    # calibrate by clicking the 4 corners (same diamond as the scout estimate)
    page.get_by_role("button", name="Re-calibrate grid").click()
    page.locator(".blueprint").scroll_into_view_if_needed()     # as a user would: all 4 corners on screen
    box = page.locator(".blueprint").bounding_box()
    for x, y in [(0.5, 0.04), (0.96, 0.5), (0.5, 0.96), (0.04, 0.5)]:
        page.mouse.click(box["x"] + box["width"] * x, box["y"] + box["height"] * y)
    check_ui("R0.1 manual grid calibration by 4 clicks", lambda: expect(page.get_by_text("grid: manual")).to_be_visible())

    page.get_by_role("button", name="Confirm and analyze").click()
    expect(page.locator(".result .badge").first).to_contain_text("approved", timeout=15000)
    log = page.locator(".runlog").inner_text()
    check("R12.2-e run log: rounds + stop reason", "Rounds: 2" in log and "approved after 2 round" in log, log.replace("\n", " "))
    check("R12.1 Verifier HARD checklist all passed", page.get_by_text("all passed").is_visible()
          and page.locator(".checklist li").filter(has_text="R10.1-b").count() >= 1)
    check("R12.2-c planner replies to objections shown", page.locator(".reply").count() >= 1, page.locator(".reply").first.inner_text())
    check("R10 timed phases table", page.get_by_text("Timed phases").is_visible() and page.locator("td", has_text="main_push").count() == 1)
    expect(page.locator(".bp-drop-ok").first).to_be_visible(timeout=5000)
    check("R10.1-b drop markers validated on map", page.locator(".bp-drop-ok").count() >= 4 and page.locator(".bp-drop-bad").count() == 0)
    check("R13 spell circles + phase arrows", page.locator("circle.bp-spell").count() >= 1 and page.locator("line.bp-phase-arrow").count() >= 1)
    tl = page.locator(".timeline").first.inner_text()
    check("R12.1 agent panel shows verifier + critic rounds", tl.count("VERIFIER") >= 2 and "revision requested" in tl)
    page.screenshot(path=f"{OUT}/10_rules_battle.png", full_page=True)

    page.get_by_role("button", name="✔ Approve plan").click()
    check_ui("R13 human approve override", lambda: expect(page.get_by_text("human approved").first).to_be_visible(timeout=10000))

    # live calls
    page.get_by_role("button", name="Start battle clock").click()
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Pause").click()
    page.locator("input[type=range]").fill("40")
    expect(page.locator(".card", has=page.get_by_role("heading", name="Live raid calls")).locator(".checklist li").first).to_be_visible(timeout=5000)
    live = page.locator(".card", has=page.get_by_role("heading", name="Live raid calls")).inner_text()
    check("R10.2 live call panel evaluates checkpoints", "upcoming" in live and "2:5" in live, live.split("\n")[1][:20])
    page.locator(".card", has=page.get_by_role("heading", name="Live raid calls")).screenshot(path=f"{OUT}/11_live_calls.png")

    # outcome -> memory
    oc = page.locator(".card", has=page.get_by_role("heading", name="Log the real result (memory)"))
    oc.get_by_label("Stars").select_option("1")
    oc.get_by_label("What failed").fill("funnel collapsed")
    oc.get_by_role("button", name="Save outcome").click()
    check_ui("R12.3 outcome saved", lambda: expect(page.get_by_text("Outcome saved to memory")).to_be_visible())

    # layout review
    lr = page.locator(".card", has=page.get_by_role("heading", name="Review this as my own base (layout rules)"))
    lr.get_by_role("button", name="Check layout").click()
    expect(lr.get_by_text("HARD (placement & slot)")).to_be_visible(timeout=5000)
    check("R8 layout check from the scanned base", lr.locator(".checklist li").count() >= 10)

    # move a drop onto the Town Hall -> HARD failure, plan withheld
    page.locator(".bp-drop").first.click()
    th = page.locator(".bp-marker", has_text="TH").bounding_box()
    page.mouse.click(th["x"] + th["width"] / 2 + 25, th["y"] + th["height"] / 2)
    expect(page.get_by_text("No plan shown: it still broke HARD rules")).to_be_visible(timeout=10000)
    check("R12.2-a edited drop into a no-deploy zone -> plan withheld", page.get_by_text("failed").first.is_visible())

    # second run on the same base cites the failed past run
    page.get_by_role("button", name="Confirm and analyze").click()
    expect(page.locator(".runlog")).to_be_visible(timeout=15000)
    page.wait_for_timeout(1500)
    note = page.locator(".note").first.inner_text() if page.locator(".note").count() else ""
    check("R12.3 memory line on second run", "similar defense counts" in note and "1 star" in note, note[:120])
    crit = page.locator(".timeline").first.inner_text()
    check("R12.3 critic cites the past run (planner justified it)", page.locator(".objection", has_text="R12.3").count() >= 1 and "justified" in page.locator(".result").inner_text())
    page.screenshot(path=f"{OUT}/12_memory_run.png", full_page=True)

    # Rules page
    page.get_by_role("link", name="Rules").click()
    expect(page.get_by_role("heading", name="WARROOM_RULES catalog (74)")).to_be_visible(timeout=5000)
    check("Rules catalog shows every rule", page.locator("tr.rule-row-HARD").count() >= 30)
    page.get_by_label("Rule kind").select_option("allowed_attack_styles")
    page.get_by_placeholder("styles, comma separated (e.g. hybrid)").fill("hybrid")
    page.get_by_role("button", name="Add rule").click()
    expect(page.get_by_text("Saved. User rules are HARD")).to_be_visible()
    page.get_by_label("Toggle allowed_attack_styles_1").click()
    check_ui("R12.4 add + toggle user rule", lambda: expect(page.get_by_text("disabled (override logged)")).to_be_visible())
    page.screenshot(path=f"{OUT}/13_rules_page.png", full_page=False)

    # History
    page.get_by_role("link", name="History").click()
    check_ui("F-19 History page shows the reported outcome", lambda: expect(page.locator("td", has_text="1 star(s)").first).to_be_visible(timeout=5000))

    # Intel
    page.get_by_role("link", name="Intel").click()
    page.get_by_role("button", name="Score war").click()
    expect(page.get_by_text("winner:")).to_be_visible()
    check("R11 war score (tie on stars -> higher destruction wins)", "winner: them" in page.locator("main").inner_text())
    page.get_by_role("button", name="Estimate").click()
    check_ui("R6 loot refuses without verified table", lambda: expect(page.get_by_text("WARROOM does not guess loot values")).to_be_visible())
    page.get_by_label("Player tag").fill("#2PP")
    page.get_by_role("button", name="Get player levels").click()
    check_ui("R14 CoC API asks for a token", lambda: expect(page.get_by_text("COC_API_TOKEN is not set")).to_be_visible())

    # R14 auto-fill on the Battle page: without a token the user gets the same clear message, nothing is filled
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Battle Mode").click()
    page.get_by_text("Fill from Clash of Clans (player tag)").click()
    page.get_by_label("Your player tag").fill("#2PP")
    page.get_by_role("button", name="Fill army").click()
    check_ui("R14 army auto-fill explains the missing token",
             lambda: expect(page.locator(".coc-fill").get_by_text("COC_API_TOKEN is not set")).to_be_visible())

    # Village rules
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Village Mode").click()
    page.get_by_role("button", name="Load sample").click()
    page.get_by_role("button", name="Plan upgrades").click()
    expect(page.get_by_text("Resource ledger")).to_be_visible(timeout=10000)
    txt = page.locator("main").inner_text()
    check("R9.2 pet house + blacksmith slots", "pet_house" in txt and "blacksmith" in txt)
    check("R9.4 ledger with caps/income", page.locator("td", has_text="shiny_ore").count() >= 1)
    check("R9.4-c magic item spent", "book_of_building × 1" in txt)
    check("R9.5 CWL window on timeline", page.locator(".gantt-cwl").count() >= 1)
    page.screenshot(path=f"{OUT}/14_village_rules.png", full_page=True)

    check("No page errors", not errors, "; ".join(errors)[:300])
    b.close()

finish("rules browser checks")
