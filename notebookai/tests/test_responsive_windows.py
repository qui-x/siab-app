"""Confere adaptação da interface no Edge do runner Windows."""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright


def main():
    root = tempfile.mkdtemp(prefix="notebookai-viewport-")
    server = subprocess.Popen([sys.executable, "-m", "gui.devserver", "--demo", "--root", root],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen("http://127.0.0.1:8765/", timeout=1).close()
                break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError("Servidor de prévia não iniciou")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                for width in (720, 900, 1100, 1440):
                    page = browser.new_page(viewport={"width": width, "height": 650})
                    page.goto("http://127.0.0.1:8765/", wait_until="domcontentloaded")
                    page.locator("#main-cards").wait_for(timeout=10000)
                    document_width = page.evaluate("document.documentElement.scrollWidth")
                    assert document_width <= width + 1, (width, document_width)
                    page.locator('[data-g="cpu"]').first.click()
                    page.locator("#sens-refresh").wait_for(timeout=10000)
                    drawer_width = page.locator("#drawer").evaluate("el => el.getBoundingClientRect().width")
                    assert drawer_width <= width, (width, drawer_width)
                    assert page.locator("#sens-body").count() == 1
                    print(f"OK viewport {width}px, gaveta {drawer_width:.0f}px")
                    page.close()
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
