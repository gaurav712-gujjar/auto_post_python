"""Ek baar chalao: Chrome khulega, Google/Flow me login karo, fir Enter dabao."""
import os
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()
PROFILE = Path(__file__).resolve().parent / "flow_profile"
URL = os.getenv("FLOW_PROJECT_URL", "https://labs.google/fx/tools/flow")

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), channel="chrome", headless=False,
        viewport={"width": 1440, "height": 900})
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(URL)
    input("Login ho jaye aur project khul jaye to yahan Enter dabao...")
    context.close()