"""Render validated HTML snapshots with Playwright and no outbound network.

Run this process in a separate, network-disabled container. It has no database
credentials and receives only a URL label and the already fetched HTML.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright


SCRIPT = """() => {
  const controls = [...document.querySelectorAll('input:not([type=hidden]), select, textarea')];
  const unlabelled = controls.filter(el => !el.labels?.length && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby') && !el.getAttribute('title'));
  const images = [...document.images];
  const missingAlt = images.filter(el => !el.hasAttribute('alt'));
  const headings = [...document.querySelectorAll('h1')];
  const horizontalOverflow = document.documentElement.scrollWidth > window.innerWidth + 2;
  return {title: document.title.slice(0, 180), controls: controls.length, unlabelled: unlabelled.length,
    images: images.length, missingAlt: missingAlt.length, h1: headings.length,
    horizontalOverflow, viewport: window.innerWidth, documentWidth: document.documentElement.scrollWidth,
    renderedTextLength: (document.body?.innerText || '').trim().length};
}"""


def audit(url, html, browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block", accept_downloads=False)
    context.route_web_socket("**/*", lambda socket: socket.close())
    page = context.new_page()
    errors = []
    blocked = set()
    page.on("pageerror", lambda error: errors.append(str(error)[:250]) if len(errors) < 5 else None)
    page.on("console", lambda message: errors.append(message.text[:250]) if message.type == "error" and len(errors) < 5 else None)

    def route_request(route):
        request = route.request
        if request.is_navigation_request() and request.url == url and request.method == "GET":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
        else:
            blocked.add(request.url[:180])
            route.abort()

    context.route("**/*", route_request)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=8000)
        page.wait_for_timeout(300)
        signals = page.evaluate(SCRIPT)
        checks = [
            {"id": "rendered-labels", "name": "Rendered form labels", "passed": signals["unlabelled"] == 0,
             "evidence": f'{signals["unlabelled"]} of {signals["controls"]} rendered controls have no accessible label.',
             "fix": "Associate each form control with a label or an accessible name."},
            {"id": "rendered-alt", "name": "Rendered image alternatives", "passed": signals["missingAlt"] == 0,
             "evidence": f'{signals["missingAlt"]} of {signals["images"]} rendered images lack an alt attribute.',
             "fix": "Add meaningful alt text, or an empty alt for decorative images."},
            {"id": "mobile-overflow", "name": "Mobile horizontal overflow", "passed": not signals["horizontalOverflow"],
             "evidence": f'Document width {signals["documentWidth"]} px at a {signals["viewport"]} px viewport.',
             "fix": "Find elements wider than the viewport and make the layout responsive."},
            {"id": "rendered-h1", "name": "Rendered primary heading", "passed": signals["h1"] == 1,
             "evidence": f'{signals["h1"]} H1 headings in the rendered document.',
             "fix": "Give the page one clear H1 heading."},
        ]
        return {"status": "partial" if blocked else "complete", "scope": "HTML snapshot with inline scripts; external requests are blocked",
                "signals": signals, "checks": checks, "errors": list(dict.fromkeys(errors))[:5],
                "blockedRequests": len(blocked), "blockedExamples": sorted(blocked)[:3]}
    finally:
        context.close()


def process_one(path, browser):
    output = path.with_name(path.name.replace(".ready", ".result.json"))
    try:
        if path.stat().st_size > 2_300_000:
            raise ValueError("Snapshot is too large.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload.get("url"), str) or not isinstance(payload.get("html"), str):
            raise ValueError("Invalid snapshot.")
        result = audit(payload["url"], payload["html"], browser)
    except Exception:
        result = {"status": "unavailable", "reason": "The browser could not render this snapshot."}
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(result), encoding="utf-8")
    temporary.replace(output)
    path.unlink(missing_ok=True)


def main():
    folder = Path(os.environ["BROWSER_JOBS_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 3 and sys.argv[1] == "--once":
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                process_one(Path(sys.argv[2]), browser)
            finally:
                browser.close()
        return
    while True:
        for stale in folder.glob("*.result.json"):
            if time.time() - stale.stat().st_mtime > 3600:
                stale.unlink(missing_ok=True)
        for path in folder.glob("*.ready"):
            child = subprocess.Popen([sys.executable, __file__, "--once", str(path)], start_new_session=True)
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            if path.exists():
                output = path.with_name(path.name.replace(".ready", ".result.json"))
                output.write_text(json.dumps({"status": "unavailable", "reason": "Browser worker timed out or crashed."}), encoding="utf-8")
                path.unlink(missing_ok=True)
        time.sleep(.2)


if __name__ == "__main__":
    main()
