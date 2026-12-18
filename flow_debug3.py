import os
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()
BASE = Path(__file__).resolve().parent
with sync_playwright() as p:
    c = p.chromium.launch_persistent_context(user_data_dir=str(BASE / "flow_profile"), channel="chrome",
        headless=False, accept_downloads=True, viewport={"width": 1440, "height": 900})
    page = c.pages[0] if c.pages else c.new_page()
    c.on("page", lambda pg: print("[NEW TAB]", pg.url))
    page.on("download", lambda d: print("[DOWNLOAD]", d.suggested_filename, d.url[:100]))
    page.on("response", lambda r: print("[VIDEO RESPONSE]", r.status, r.url[:120])
            if "video" in (r.headers.get("content-type", "")) or ".mp4" in r.url else None)
    page.goto(os.getenv("FLOW_PROJECT_URL"), wait_until="domcontentloaded")
    page.wait_for_timeout(10000)
    page.get_by_role("button", name="Open video in editor").first.click(timeout=30000)
    page.wait_for_timeout(6000)
    page.get_by_role("button", name="Download media").click(timeout=30000)
    page.get_by_role("menuitem", name="720p Original size").click(timeout=30000)
    print("[INFO] clicked 720p, 60 sec dekh raha hoon (kuch mat chhuo)")
    for i in range(6):
        page.wait_for_timeout(10000)
        page.screenshot(path=f"flow_after_{i}.png")
        print("[INFO] t =", (i + 1) * 10, "s, tabs:", len(c.pages))
    c.close()