"""Browser end-to-end check of the core WARROOM UI (mock backend). See e2e/README.md."""
import os
import tempfile

import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from a11y_audit import audit
from checks import check, check_ui, finish
from config import UI as BASE

OUT = os.environ.get("E2E_SHOTS", "e2e-screenshots")
os.makedirs(OUT, exist_ok=True)



def make_png(path):
    img = Image.new("RGB", (900, 600), (90, 130, 60))
    for i in range(0, 900, 60):
        for j in range(0, 600, 60):
            if (i + j) // 60 % 3 == 0:
                img.paste((150, 120, 80), (i, j, i + 40, j + 40))
    img.save(path)


def make_video(path):
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10, (640, 360))
    for i in range(40):
        f = np.full((360, 640, 3), (i * 6) % 255, np.uint8)
        f[:, : (i * 15) % 640] = 50
        if i == 20:
            f = np.kron((np.indices((45, 80)).sum(axis=0) % 2) * 255, np.ones((8, 8))).astype(np.uint8)
            f = np.stack([f] * 3, axis=-1)
        vw.write(f)
    vw.release()


png = os.path.join(tempfile.gettempdir(), "enemy_base.png")
mp4 = os.path.join(tempfile.gettempdir(), "base_scan.mp4")
make_png(png)
make_video(mp4)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    console_errors = []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(str(e)))

    # ---------------- Overview
    page.goto(BASE + "/")
    expect(page.get_by_text("Mock mode: agent outputs are simulated")).to_be_visible()
    check("F-15 mock + unverified banners", page.get_by_text("Unverified game data").is_visible())
    check("F-18 footer disclaimer", "Not affiliated with or endorsed by Supercell" in page.locator("footer").inner_text())

    # ---------------- Login: a player tag loads the profile; without a token the user is told and can go on as guest
    check_ui("Login screen asks for a player tag", lambda: expect(page.get_by_label("Player tag")).to_be_visible())
    page.get_by_label("Player tag").fill("#2PP")
    page.get_by_role("button", name="Load my profile").click()
    check_ui("R14 login without COC_API_TOKEN explains it and offers guest mode",
             lambda: expect(page.get_by_text("COC_API_TOKEN is not set")).to_be_visible())
    page.get_by_role("button", name="Continue as guest").click()
    check_ui("Dashboard after guest login", lambda: expect(page.get_by_role("heading", name="Command dashboard")).to_be_visible())
    dash = page.locator("main").inner_text()
    check("Dashboard sections: economy, layout, war room, battle and scan history",
          all(h in dash for h in ["Upgrade & Economy Planning", "Your base layout", "War Room glimpse",
                                  "Battle history", "Scan history"]))
    page.screenshot(path=f"{OUT}/01_overview.png", full_page=True)

    # ---------------- Battle: army + screenshot upload
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Battle Mode").click()
    covers = page.get_by_label("Battle Mode covers").inner_text()
    check("Battle Mode bar lists its three criteria", all(c in covers for c in [
        "Battle & Scouting Intelligence", "Agent Teamwork & Guardrails", "War Room Dashboard & Polish"]))
    expect(page.get_by_role("heading", name="Battle Intelligence")).to_be_visible()
    check("F-04 intake asks one question", page.locator(".intake-q").inner_text().count("?") >= 1,
          page.locator(".intake-q").inner_text())
    page.get_by_role("button", name="Use demo army").click()
    page.locator("input[type=file]").set_input_files(png)
    expect(page.locator(".bp-marker")).to_have_count(7, timeout=10000)
    check("A-02 upload shows 7 markers on processed image",
          page.locator(".blueprint img").get_attribute("src").find("/scans/") >= 0)
    check("F-07 estimated and unknown markers differ", page.locator(".bp-estimated").count() == 6 and page.locator(".bp-unknown").count() == 1)
    # edit a detection level -> manual/confirmed
    page.get_by_label("Level of town_hall_1").fill("12")
    row = page.locator("tr", has=page.get_by_label("Level of town_hall_1"))
    check("F-03 edited row shows manual/confirmed", "manual" in row.inner_text() and "confirmed" in row.inner_text())
    # click-to-add
    page.get_by_label("Tag by clicking the image").check()
    box = page.locator(".blueprint").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.15, box["y"] + box["height"] * 0.2)
    expect(page.locator(".bp-marker")).to_have_count(8)
    check("F-03 click adds a confirmed marker", page.locator(".bp-confirmed").count() == 2)
    page.get_by_label("Tag by clicking the image").uncheck()
    page.screenshot(path=f"{OUT}/02_battle_scouted.png", full_page=True)

    # ---------------- Analyze + polling
    page.get_by_role("button", name="Confirm and analyze").click()
    expect(page.locator(".result .badge").first).to_contain_text("approved", timeout=15000)
    tl = page.locator(".timeline").first.inner_text()
    check("UC-B6 revision visible in agent panel", "revision requested" in tl)
    check("F-22 provisional badge next to recommended", page.get_by_text("provisional: unverified game data").first.is_visible()
          and page.locator(".result").get_by_text("recommended").first.is_visible())
    check("F-21 blueprint geometry drawn", page.locator(".bp-entry").count() == 1 and page.locator(".bp-step").count() >= 3
          and page.locator("polygon.bp-trap").count() == 1 and page.locator("polyline.bp-funnel").count() == 1
          and page.locator(".bp-priority").count() >= 3)
    check("F-08 trap zone labelled uncertain", "possible trap zone (uncertain)" in page.locator(".bp-label-trap").inner_text())
    cost_text = page.locator(".result .cost-card").inner_text()
    check("F-09 cost incl. scout", "includes scout" in cost_text, cost_text.replace("\n", " "))
    page.screenshot(path=f"{OUT}/03_battle_result.png", full_page=True)

    # F-02: markers keep their place on the image when the window is resized
    def marker_rel():
        img = page.locator(".blueprint img").bounding_box()
        mk = page.locator(".bp-marker .bp-dot").first.bounding_box()
        return ((mk["x"] + mk["width"] / 2 - img["x"]) / img["width"], (mk["y"] + mk["height"] / 2 - img["y"]) / img["height"])

    before = marker_rel()
    page.set_viewport_size({"width": 1000, "height": 800})
    page.wait_for_timeout(300)
    after = marker_rel()
    page.set_viewport_size({"width": 1366, "height": 900})
    check("F-02 overlay stays aligned after resize (within 2% of the image)", abs(before[0] - after[0]) < 0.02 and abs(before[1] - after[1]) < 0.02,
          f"{before} -> {after}")

    # D-45 voice battle coach: commands on the game's countdown, exact times from the plan
    coach = page.get_by_label("Voice battle coach")
    first = coach.locator(".coach-item").first.inner_text()
    check("D-45 voice coach lists timed commands on the 3:00 countdown",
          coach.locator(".coach-item").count() >= 5 and first.startswith("3:00"), first.replace("\n", " ")[:80])
    check("D-45 spells are placed by name", "near Inferno Tower" in coach.inner_text())
    coach.get_by_role("button", name="▶ Start voice coach").click()
    check_ui("D-45 coach clock runs and names the next command",
             lambda: expect(coach.locator(".coach-next")).to_contain_text("next at", timeout=5000))
    coach.get_by_role("button", name="■ Stop coach").click()

    # UC-B8 Ask box highlights matches; UC-B18 callout view steps through the plan
    page.get_by_label("Ask about this base").fill("Where is the air defense?")
    page.get_by_role("button", name="Ask", exact=True).click()
    check_ui("UC-B8 ask box answers and highlights", lambda: expect(page.locator(".bp-highlight").first).to_be_visible())
    callout = page.get_by_label("Callout view")
    first = callout.locator(".callout-text").inner_text()
    callout.get_by_role("button", name="Next ▶").click()
    check("UC-B18 callout Next moves to the next instruction", callout.locator(".callout-text").inner_text() != first
          and "Callout 2/" in callout.locator("h3").inner_text())

    # ---------------- Advisor
    page.get_by_role("button", name="Suggest strategies and troop sets").click()
    expect(page.locator(".advice").first).to_be_visible(timeout=10000)
    adv = page.locator(".card-ai").inner_text()
    check("Advisor: strategies with current army", "With your current army" in adv and "passes checks" in adv)
    check("Advisor: alternative troop sets checked", "Other troop sets you could bring" in adv and "fits your army" in adv)
    check("Advisor: honest labels", "not simulated" in adv and "not a win probability" in adv)
    page.locator(".card-ai").screenshot(path=f"{OUT}/04_advisor.png")

    # ---------------- Overrides
    page.get_by_label("Reason for rejecting the plan").fill("Try a north entry")
    page.get_by_role("button", name="Reject plan").click()
    expect(page.locator(".timeline").first).to_contain_text("Override: reject_plan", timeout=10000)
    check_ui("F-11 reject plan override -> new plan", lambda: expect(page.locator(".result .badge").first).to_contain_text("approved", timeout=15000))
    page.get_by_role("button", name="Re-run Critic").click()
    check_ui("F-11 re-run critic", lambda: expect(page.locator(".timeline").first).to_contain_text("Critic re-run", timeout=10000))

    # ---------------- Video scout
    page.locator("input[type=file]").set_input_files(mp4)
    expect(page.get_by_text("Video scouted: used the sharpest frame at 2.0s")).to_be_visible(timeout=15000)
    check("Video scout: sharpest frame used and markers drawn", page.locator(".bp-marker").count() == 7)
    page.screenshot(path=f"{OUT}/05_video_scout.png", full_page=True)

    # ---------------- Bad upload message
    bad = os.path.join(tempfile.gettempdir(), "fake.png")
    open(bad, "wb").write(b"%PDF-1.4 not an image")
    page.locator("input[type=file]").set_input_files(bad)
    check_ui("F-06 bad upload friendly message (415)", lambda: expect(page.get_by_text("Unsupported file.")).to_be_visible(timeout=10000))

    # ---------------- Cached demo
    page.get_by_role("button", name="Load cached demo").click()
    expect(page.get_by_text("Cached run (simulated): image not stored")).to_be_visible(timeout=10000)
    check("A-12 cached demo on neutral grid", page.locator(".blueprint-grid").count() == 1)

    # ---------------- Village
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Village Mode").click()
    check("Village Mode bar lists Upgrade & Economy Planning",
          "Upgrade & Economy Planning" in page.get_by_label("Village Mode covers").inner_text())
    page.get_by_role("button", name="Load sample").click()
    page.get_by_role("button", name="Plan upgrades").click()
    expect(page.get_by_text("reviewer approved")).to_be_visible(timeout=10000)
    skipped = page.locator(".skipped").inner_text()
    check("UC-V3 King blocked by rule (rule checked before war)", "user_rule" in skipped, skipped.replace("\n", " "))
    check("F-13 timeline with war window", page.locator(".gantt-war").count() >= 1 and page.locator(".gantt-bar").count() >= 3)
    page.get_by_role("button", name="Lock").first.click()
    check_ui("UC-V5 lock logged", lambda: expect(page.get_by_text("Builder B1 locked (logged).")).to_be_visible())
    page.screenshot(path=f"{OUT}/06_village.png", full_page=True)

    # ---------------- Overview alerts + War room
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Home").click()
    check("F-20 overview alerts from saved village", page.get_by_text("War starts within 24 hours.").is_visible())
    check_ui("Dashboard scan history lists this session's scans",
             lambda: expect(page.locator(".card", has=page.get_by_role("heading", name="Scan history"))
                            .get_by_text("buildings").first).to_be_visible())
    check_ui("Dashboard war room glimpse shows agent events",
             lambda: expect(page.locator(".glimpse li").first).to_be_visible())
    check("Dashboard shows the last village plan", "Last plan" in page.locator("main").inner_text())
    page.get_by_role("link", name="View events").first.click()
    expect(page.get_by_role("heading", name="Agent War Room")).to_be_visible()
    expect(page.locator(".tl-item").first).to_be_visible(timeout=10000)
    ov = page.locator(".card", has=page.get_by_role("heading", name="Override log")).inner_text()
    check("UC-X4 override log in war room", "reject plan" in ov and "rerun critic" in ov, ov.replace("\n", " ")[:80])
    page.screenshot(path=f"{OUT}/07_war_room.png", full_page=True)

    # ---------------- Mobile width
    m = browser.new_page(viewport={"width": 390, "height": 844})
    m.goto(BASE + "/battle")
    expect(m.get_by_role("heading", name="Battle Intelligence")).to_be_visible()
    overflow = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check("F-14 usable at 390px (no horizontal overflow)", not overflow)
    m.screenshot(path=f"{OUT}/08_mobile_battle.png", full_page=True)

    # deliberate errors: the fake-PDF upload (415) and the login without a Clash of Clans token (503)
    real = [e for e in console_errors if "status of 415" not in e and "status of 503" not in e]
    for path in ["/", "/battle", "/village", "/war-room", "/history", "/rules", "/intel", "/demo"]:
        page.goto(BASE + path)
        page.wait_for_timeout(400)
        problems = audit(page)
        check(f"a11y audit {path}", not problems, "; ".join(problems)[:200])
    check("No console errors (besides the deliberate 415 and 503)", not real, "; ".join(real)[:300])
    browser.close()

finish("browser checks")
