"""Verify the illustrated Aiya story in Chromium, including offline refreshes."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

parser = argparse.ArgumentParser()
parser.add_argument('--chrome')
parser.add_argument('--screenshots', type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
if args.screenshots:
    args.screenshots.mkdir(parents=True, exist_ok=True)

with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root)) as server, sync_playwright() as playwright:
    Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}/'
    browser = playwright.chromium.launch(executable_path=args.chrome, args=['--no-sandbox'])
    for label, width, height in [('phone', 390, 844), ('tablet', 1280, 800)]:
        context = browser.new_context(viewport={'width': width, 'height': height})
        context.add_init_script("Date.now=()=>1794934800000; localStorage.setItem('hangul-starland-v1', JSON.stringify({sound:false}));")
        page = context.new_page()
        page.goto(url)
        page.wait_for_function('!!navigator.serviceWorker.controller', timeout=120000)
        page.goto(url + 'stories.html')
        tile = page.locator('[data-book="26"]')
        tile.locator('img').evaluate('img => img.decode()')
        assert '낭독판' not in tile.inner_text()
        tile.click()
        assert page.locator('#artNote').is_visible()
        for i in range(10):
            picture = page.locator('#scene img')
            picture.evaluate('img => img.decode()')
            assert picture.get_attribute('src').endswith(f'.{i:02}.webp')
            assert picture.get_attribute('alt')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if i == 2 and args.screenshots:
                page.screenshot(path=args.screenshots / f'{label}.png', full_page=True)
            if i < 9:
                page.locator('#next').click()
        page.locator('#back').click()
        context.set_offline(True)
        for _ in range(6):
            page.reload()
        tile.locator('img').evaluate('img => img.decode()')
        tile.click()
        for i in range(10):
            picture = page.locator('#scene img')
            picture.evaluate('img => img.decode()')
            assert picture.get_attribute('src').endswith(f'.{i:02}.webp')
            if i < 9:
                page.locator('#next').click()
        context.close()
        print(f'PASS {label}: cover and ten decoded scenes online and offline, six reloads, no horizontal overflow', flush=True)
