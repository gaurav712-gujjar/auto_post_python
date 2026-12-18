import os
import time
from pathlib import Path
from threading import Lock
from uuid import uuid4
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, Error

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / 'flow_profile'
DOWNLOAD_DIR = BASE_DIR / 'downloads'
DOWNLOAD_DIR.mkdir(exist_ok=True)
FLOW_URL = os.getenv('FLOW_PROJECT_URL', 'PASTE_YOUR_FLOW_PROJECT_URL_HERE')
HEADLESS = os.getenv('FLOW_HEADLESS', '1') == '1'  # .env me FLOW_HEADLESS=0 = browser dikhega
browser_lock = Lock()
QUALITY = os.getenv('FLOW_QUALITY', '720p Original size')  # ya '1080p Upscaled' (der lagti hai)


def generate_video(prompt: str) -> str:
    if not prompt.strip():
        raise ValueError('Prompt cannot be empty')
    if not FLOW_URL.startswith('https://'):
        raise ValueError('Set FLOW_PROJECT_URL in .env to your existing Google Flow project URL')

    with browser_lock, sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel='chrome',
            headless=HEADLESS,
            accept_downloads=True,
            viewport={'width': 1440, 'height': 900},
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            print('[INFO] Opening Google Flow')
            page.goto(FLOW_URL, wait_until='domcontentloaded', timeout=60000)
            textbox = page.get_by_role('textbox', name='What do you want to create?')
            textbox.wait_for(state='visible', timeout=60000)
            videos = page.get_by_role('button', name='Open video in editor')
            old_count = videos.count()
            # Mark existing buttons so an old video is not selected by position.
            marker = uuid4().hex
            videos.evaluate_all('(els, marker) => els.forEach(e => e.setAttribute("data-reel-old", marker))', marker)
            print('[INFO] Entering prompt')
            textbox.fill(prompt)
            # Enter submission is provisional; verify against your Flow UI.
            page.get_by_role('button', name='Start generation').click(timeout=30000)
            print('[INFO] Waiting for new video')
            deadline = time.monotonic() + 600
            approval = page.get_by_role('radio', name='Always approve in project')
            approval_logged = False
            while time.monotonic() < deadline:
                if approval.count() == 1 and approval.is_visible():
                    if approval.get_attribute('aria-checked') == 'true':
                        if not approval_logged:
                            print('[INFO] Approval already selected')
                            approval_logged = True
                    else:
                        raise RuntimeError('Manual project approval required; review in normal Chrome')
                if videos.count() > old_count:
                    fresh = videos.and_(page.locator(f':not([data-reel-old="{marker}"])'))
                    if fresh.count() == 1 and fresh.is_visible() and fresh.is_enabled():
                        fresh.click(timeout=10000)
                        break
                page.wait_for_timeout(2000)
            else:
                raise TimeoutError('No uniquely identifiable new video within 10 minutes; check submission and project settings')
            print('[SUCCESS] New video editor opened')
            page.get_by_role('button', name='Download media').click(timeout=600000)  # clip ban ne tak enable nahi hota
            # Listen before choosing quality, as download may start immediately.
            print('[INFO] Requesting download')
            with page.expect_download(timeout=600000) as info:
                page.get_by_role('menuitem', name=QUALITY).click(timeout=30000)
            download = info.value
            path = DOWNLOAD_DIR / f'video_{uuid4().hex}.mp4'
            download.save_as(str(path))
            if path.stat().st_size == 0:
                path.unlink()
                raise RuntimeError('Downloaded file is empty')
            print('[SUCCESS] Video saved:', path)
            return str(path)
        except Exception as exc:
            print('[ERROR]', exc)
            try:
                page.screenshot(path=str(BASE_DIR / 'flow_error.png'))
            except Error:
                pass
            raise
        finally:
            try:
                context.close()
            except Error:
                pass


if __name__ == '__main__':
    prompt = input('Enter video prompt (single line): ')
    print(generate_video(prompt))