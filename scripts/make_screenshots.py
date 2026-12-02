"""Takes the screenshots used in README.md, from the fictional demo data only.

    pip install playwright && playwright install chromium
    python scripts/make_screenshots.py

It copies examples/home to a temporary folder, runs the real site on it, and saves PNGs to docs/screenshots/. It never reads
workspace/, so no personal data can appear in a screenshot. Review the images before committing them.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"

# (file name, route, what to do after it loads, viewport) in the order they appear in the README
SHOTS = [
    ("01-overview", "#overview", None, (1360, 820)),
    ("02-review-wording", "#review", "review", (1360, 900)),
    ("03-draft-editor", "#workshop", "draft", (1360, 900)),
    ("04-templates", "#templates", "templates", (1360, 900)),
    ("05-source-library", "#library", "library", (1360, 820)),
    ("06-owner-questions", "#questions", None, (1360, 760)),
    ("07-on-a-phone", "#review", "review", (390, 844)),
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_up(base: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/", timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit("the site did not start")


def show_pdf_as_image(page) -> None:
    """Headless Chromium cannot draw a PDF inside the page, so show the same rendered PDF as an image in its frame."""
    import io
    import pdfplumber
    src = page.evaluate("document.querySelector('#pdf').src")
    data = urllib.request.urlopen(src, timeout=20).read()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        buffer = io.BytesIO()
        pdf.pages[0].to_image(resolution=110).original.save(buffer, format="PNG")
    import base64
    uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    page.evaluate("""(uri) => {
        const frame = document.querySelector('#pdf');
        const img = document.createElement('img');
        img.src = uri; img.alt = 'Rendered resume PDF';
        img.style.cssText = 'width:100%;height:100%;object-fit:contain;background:#4a4d52;display:block';
        frame.replaceWith(img);
    }""", uri)
    page.wait_for_timeout(500)


def settle(page, action):
    page.wait_for_load_state("load")
    page.wait_for_timeout(800)
    if action == "review":
        page.wait_for_selector(".rv-col, [data-item]", timeout=15000)
        first = page.locator("[data-item]").first
        if first.count():
            first.click()
    elif action == "draft":
        page.wait_for_function("document.querySelector('#pdf') && document.querySelector('#pdf').src && document.querySelector('#pdf').src.includes('/render/')", timeout=30000)
        page.wait_for_timeout(1500)
        show_pdf_as_image(page)
    elif action == "templates":
        page.wait_for_timeout(6000)
    elif action == "library":
        page.get_by_text("MASTER SOURCE", exact=True).first.click()
        page.wait_for_timeout(1200)
    page.wait_for_timeout(700)


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Install Playwright first: pip install playwright && playwright install chromium")
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="resume-shots-"))
    home = tmp / "home"
    shutil.copytree(ROOT / "examples" / "home", home)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "RESUME_HOME": str(home), "PYTHONIOENCODING": "utf-8"}
    server = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "resume_workshop" / "serve.py"), str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_up(base)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for name, route, action, (w, h) in SHOTS:
                ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, reduced_motion="reduce",
                                          color_scheme="dark")
                page = ctx.new_page()
                page.goto(base + "/" + route)
                settle(page, action)
                page.screenshot(path=str(OUT / f"{name}.png"))
                print("saved", f"docs/screenshots/{name}.png")
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
