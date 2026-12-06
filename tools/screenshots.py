"""Take README screenshots with Python playwright driving the system Chrome.

Usage: python tools/screenshots.py http://127.0.0.1:8792 http://127.0.0.1:8791
(UI base URL, fixture site base URL). No browser download is needed.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


def main(ui: str, fixture: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        page = browser.new_context(viewport={"width": 1000, "height": 760}, device_scale_factor=1).new_page()

        page.goto(f"{ui}/crawl")
        page.fill("textarea[name=seeds]", fixture + "/")
        page.fill("input[name=max_pages]", "40")
        page.fill("input[name=max_depth]", "3")
        page.fill("input[name=delay]", "0.15")
        page.click("button[type=submit]")
        time.sleep(0.8)
        page.screenshot(path=OUT / "04-crawl-running.png")
        page.wait_for_selector("[data-finished=true]", timeout=60000)
        time.sleep(0.5)
        page.screenshot(path=OUT / "05-crawl-finished.png", full_page=True)

        page.goto(f"{ui}/")
        page.screenshot(path=OUT / "01-search-home.png")

        page.goto(f"{ui}/?q=wyszukiwarce")
        page.screenshot(path=OUT / "02-search-results-pl.png")

        page.goto(f"{ui}/?q=krak*&lang=pl")
        page.screenshot(path=OUT / "03-prefix-filter.png")

        page.goto(f"{ui}/stats")
        page.screenshot(path=OUT / "06-word-stats.png", full_page=True)

        page.goto(f"{ui}/lang/en")
        page.goto(f"{ui}/?q=search+engines&lang=en")
        page.screenshot(path=OUT / "07-search-results-en.png")
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/"))
