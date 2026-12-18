import os
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()
PROFILE = Path(__file__).resolve().parent / "flow_profile"
with sync_playwright() as p:
    c = p.chromium.launch_persistent_context(user_data_dir=str(PROFILE), channel="chrome",
        headless=False, viewport={"width": 1440, "height": 900})
    page = c.pages[0] if c.pages else c.new_page()
    page.goto(os.getenv("FLOW_PROJECT_URL"), wait_until="domcontentloaded")
    page.wait_for_timeout(15000)
    print("URL:", page.url)
    print("--- textboxes ---")
    for e in page.get_by_role("textbox").all():
        print(repr(e.get_attribute("aria-label")), repr(e.get_attribute("placeholder")), e.is_visible())
    print("--- buttons ---")
    for e in page.get_by_role("button").all():
        t = (e.get_attribute("aria-label") or e.inner_text() or "").strip().replace("\n", " ")
        if t: print(repr(t[:60]), e.is_visible())
    page.screenshot(path="flow_debug.png")
    c.close()