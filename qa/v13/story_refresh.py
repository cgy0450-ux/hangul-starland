"""Verify real story shelf reloads locally or at a deployed site URL."""
import argparse
import functools
import http.server
from pathlib import Path
import threading
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def books(page):
    return set(page.locator("[data-book]").evaluate_all(
        """cards => {
            const ids = cards.map(card => Number(card.dataset.book));
            if (ids.length !== 3 || new Set(ids).size !== 3 ||
                !ids.some(id => JoyiDaily.characterStoryIds.includes(id))) {
                throw Error('Expected three distinct books and a character story: ' + ids);
            }
            return ids;
        }"""
    ))


def verify(browser, url, screenshots):
    for label, width, height in [('phone', 390, 844), ('tablet', 1280, 800)]:
        context = browser.new_context(viewport={'width': width, 'height': height})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(urljoin(url, 'stories.html'))
        previous = books(page)
        seen = previous.copy()
        for _ in range(24):
            page.reload()
            selected = books(page)
            assert previous.isdisjoint(selected), (label, previous, selected)
            previous = selected
            seen.update(selected)
        assert len(seen) == page.evaluate('JoyiDaily.storyTotal'), (label, seen)
        page.locator('[data-book]').first.click()
        assert page.locator('#reader').is_visible()
        page.locator('#back').click()
        assert books(page) == previous
        page.locator('#shelf img').evaluate_all('imgs => Promise.all(imgs.map(img => img.decode()))')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        if screenshots:
            page.screenshot(path=screenshots / f'{label}.png', full_page=True)
        # Install the real worker through the home page, then refresh the cached shelf.
        page.goto(url)
        page.wait_for_function('!!navigator.serviceWorker.controller', timeout=120_000)
        page.goto(urljoin(url, 'stories.html'))
        previous = books(page)
        context.set_offline(True)
        for _ in range(3):
            page.reload()
            selected = books(page)
            assert previous.isdisjoint(selected), (label, previous, selected)
            previous = selected
        page.locator('#shelf img').evaluate_all('imgs => Promise.all(imgs.map(img => img.decode()))')
        assert not errors, errors
        context.close()
        print(f'PASS {label}: 24 online and 3 offline reloads, all books rotate, reader/back and cover images')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url')
    parser.add_argument('--chrome')
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=ROOT)) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = args.url or f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.chrome, args=['--no-sandbox'])
            verify(browser, url, args.screenshots)


if __name__ == '__main__':
    main()
