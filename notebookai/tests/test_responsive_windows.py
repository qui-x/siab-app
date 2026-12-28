"""Confere adaptação da interface no Edge do runner Windows."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright


def main():
    root = tempfile.mkdtemp(prefix="notebookai-viewport-")
    fake_program_files = Path(tempfile.mkdtemp(prefix="notebookai-legacy-program-files-"))
    # Simulate a previous installation, outside the canonical runtime.
    legacy_logs = fake_program_files / "NotebookAI" / "NotebookAI_runtime" / "Logs"
    legacy_logs.mkdir(parents=True)
    (legacy_logs / "2026-01-01.txt").write_text("historico antigo", encoding="utf-8")
    env = dict(os.environ)
    env["ProgramFiles"] = str(fake_program_files)
    env["ProgramFiles(x86)"] = str(fake_program_files)
    server = subprocess.Popen([sys.executable, "-m", "gui.devserver", "--demo", "--root", root],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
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
                    page.locator("#drawer-x").click()
                    for section in ("historico", "apps", "eventos", "config", "sobre", "painel"):
                        page.locator(f'#nav [data-p="{section}"]').click()
                        page.wait_for_timeout(450)
                        assert page.locator("#content").inner_text().strip(), (width, section, "conteúdo vazio")
                        measured = page.evaluate("""() => ({
                            document: document.documentElement.scrollWidth,
                            content: document.querySelector('#content').scrollWidth,
                            available: document.querySelector('#content').clientWidth
                        })""")
                        assert measured["document"] <= width + 1, (width, section, measured)
                        assert measured["content"] <= measured["available"] + 1, (width, section, measured)
                        if section == "config":
                            page.locator("#legacy-card").wait_for(timeout=10000)
                            page.locator(".li-confirm").wait_for(timeout=10000)
                            assert "1 TXT" in page.locator("#li-sources").inner_text()
                            if width == 1440:
                                assert page.locator(".li-import").is_disabled()
                                page.locator(".li-confirm").check()
                                assert page.locator(".li-import").is_enabled()
                                page.locator(".li-import").click()
                                page.get_by_text("Importação solicitada.", exact=False).wait_for(timeout=10000)
                                assert page.locator(".li-import").is_disabled()
                    print(f"OK viewport {width}px, seis paineis e gaveta {drawer_width:.0f}px")
                    page.close()
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()

